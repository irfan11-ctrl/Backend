import os
import cv2
import uuid
import asyncio
import logging
import subprocess
import yt_dlp
from arq.connections import RedisSettings

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("ClipAI-Engine")

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
STORAGE_DIR = os.path.join(BASE_DIR, "storage")
os.makedirs(STORAGE_DIR, exist_ok=True)

# =====================================================================
# CORE FUNGSI MANUAL
# =====================================================================

def sync_download_video(video_url, output_dir):
    logger.info(f"📥 Memulai unduh video original dari: {video_url}")
    unique_id = uuid.uuid4().hex
    ydl_opts = {
        'format': 'bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best',
        'outtmpl': os.path.join(output_dir, f"raw_{unique_id}_%(id)s.%(ext)s"),
        'quiet': True,
        'no_warnings': True
    }
    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(video_url, download=True)
        return ydl.prepare_filename(info)

def sync_opencv_smart_tracker(video_path, start_time, end_time):
    logger.info(f"🔍 OpenCV melacak objek wajah pada rentang waktu manual {start_time}s - {end_time}s...")
    cap = cv2.VideoCapture(video_path)
    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
        
    crop_width = int(height * (9 / 16))
    if crop_width > width:
        crop_width = width
    max_x = width - crop_width
    
    face_cascade = cv2.CascadeClassifier(cv2.data.haarcascades + 'haarcascade_frontalface_default.xml')
    
    target_width = 400
    scale_factor = width / target_width
    target_height = int(height / scale_factor)
    
    # ⚡ OPTIMASI 1: Lompat langsung ke milidetik target start_time (Membangkas waktu skip frame)
    cap.set(cv2.CAP_PROP_POS_MSEC, start_time * 1000)
    
    # Set indeks frame awal kalkulasi sesuai waktu lompat
    frame_idx = int(start_time * fps)
    
    # Lakukan sampling deteksi setiap 0.5 detik sekali (lebih dari cukup & meringankan beban kerja CPU)
    sample_rate = int(fps * 0.5) 
    
    detected_x_positions = []

    while cap.isOpened():
        ret, frame = cap.read()
        if not ret:
            break
            
        timestamp = frame_idx / fps
        
        # Jika pelacakan sudah melewati batas akhir manual, langsung hentikan loop
        if timestamp > end_time:
            break
            
        if frame_idx % sample_rate == 0:
            small_frame = cv2.resize(frame, (target_width, target_height))
            gray = cv2.cvtColor(small_frame, cv2.COLOR_BGR2GRAY)
            faces = face_cascade.detectMultiScale(gray, 1.1, 5, minSize=(30, 30))
            
            if len(faces) > 0:
                x, _, w, _ = faces[0]
                orig_x = x * scale_factor
                orig_w = w * scale_factor
                target_center_x = orig_x + (orig_w / 2)
                target_x = target_center_x - (crop_width / 2)
                target_x = max(0, min(target_x, max_x))
                detected_x_positions.append(target_x)
                
        frame_idx += 1
        
    cap.release()
    
    avg_x = sum(detected_x_positions) / len(detected_x_positions) if detected_x_positions else max_x / 2
    return {"crop_width": crop_width, "crop_height": height, "crop_expr_x": f"{avg_x:.2f}"}


def sync_ffmpeg_render_clip(video_path, crop_width, crop_height, crop_expr_x, start_time, end_time, output_path):
    logger.info("🎬 Memotong durasi dan mengubah aspek rasio menjadi 9:16 vertikal...")
    filter_expr = f"crop={crop_width}:{crop_height}:{crop_expr_x}:(in_h-out_h)/2"
    
    cmd = [
        'ffmpeg', '-y',
        '-ss', str(start_time), '-to', str(end_time), '-i', video_path,
        '-vf', filter_expr,
        '-map', '0:v:0', '-map', '0:a:0?',
        '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-crf', '22', '-preset', 'veryfast',
        '-c:a', 'aac',
        output_path
    ]
    
    startupinfo = subprocess.STARTUPINFO()
    startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    
    result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, startupinfo=startupinfo)
    if result.returncode != 0:
        raise Exception(f"FFmpeg Error: {result.stderr.decode('utf-8', errors='ignore')}")

# =====================================================================
# ASYNC WORKER TASK
# =====================================================================

async def task_worker_1_audio(ctx, video_url: str, start_time: float, end_time: float):
    logger.info(f"🔥 Memulai pemrosesan video manual. Range: {start_time}s - {end_time}s")
    loop = asyncio.get_event_loop()
    unique_id = uuid.uuid4().hex
    
    raw_video_path = None
    final_output_path = os.path.join(STORAGE_DIR, f"ClipAI_Manual_{unique_id}.mp4")
    
    try:
        # Step 1: Download Video
        raw_video_path = await loop.run_in_executor(None, sync_download_video, video_url, STORAGE_DIR)
        
        # Step 2: Lacak Koordinat Wajah Otomatis pada Detik Pilihan User
        crop_data = await loop.run_in_executor(None, sync_opencv_smart_tracker, raw_video_path, start_time, end_time)
        
        # Step 3: Potong & Crop pakai FFmpeg
        await loop.run_in_executor(
            None, sync_ffmpeg_render_clip,
            raw_video_path, crop_data["crop_width"], crop_data["crop_height"],
            crop_data["crop_expr_x"], start_time, end_time, final_output_path
        )
        
        # Bersihkan file induk berukuran besar
        if raw_video_path and os.path.exists(raw_video_path):
            os.remove(raw_video_path)
            
        logger.info("✅ Klip video manual berhasil diproduksi!")
        return {
            "status": "success",
            "mode": "manual_selection",
            "time_range": f"{start_time}s - {end_time}s",
            "saved_at": final_output_path
        }
    except Exception as e:
        logger.error(f"❌ Pemrosesan gagal: {str(e)}")
        if raw_video_path and os.path.exists(raw_video_path):
            try: os.remove(raw_video_path)
            except: pass
        return {"status": "failed", "error": str(e)}

class WorkerSettings:
    functions = [task_worker_1_audio]
    redis_settings = RedisSettings(host="127.0.0.1", port=6379)
    max_jobs = 1
    job_timeout = 900