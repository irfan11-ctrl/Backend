import sys
import asyncio

if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())

import os
import shutil
import subprocess
import uuid
import json
import traceback
from typing import List, Optional
from fastapi import FastAPI, HTTPException, Form, File, UploadFile, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel
import yt_dlp

from viral_tracker import extract_youtube_heatmap, find_viral_windows_from_heatmap

try:
    from faster_whisper import WhisperModel
    HAS_WHISPER = True
except ImportError:
    HAS_WHISPER = False

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

UPLOADS_DIR = "uploads"
RESULTS_DIR = "results"
PREVIEWS_DIR = "previews"

os.makedirs(UPLOADS_DIR, exist_ok=True)
os.makedirs("output_clips", exist_ok=True)
os.makedirs(RESULTS_DIR, exist_ok=True)
os.makedirs(PREVIEWS_DIR, exist_ok=True)

app.mount("/results", StaticFiles(directory=RESULTS_DIR), name="results")
app.mount("/clips", StaticFiles(directory="output_clips"), name="clips")
app.mount("/previews", StaticFiles(directory=PREVIEWS_DIR), name="previews")
app.mount("/uploads", StaticFiles(directory=UPLOADS_DIR), name="uploads")

tasks_db = {}
whisper_model_instance = None

def get_whisper_model():
    global whisper_model_instance
    if whisper_model_instance is None and HAS_WHISPER:
        whisper_model_instance = WhisperModel("small", device="cpu", compute_type="int8")
    return whisper_model_instance

class MergeClipsRequest(BaseModel):
    clip_paths: List[str]

def format_ass_time(s: float) -> str:
    hrs = int(s // 3600)
    mins = int((s % 3600) // 60)
    secs = int(s % 60)
    cs = int(round((s % 1) * 100))
    if cs >= 100:
        cs -= 100
        secs += 1
    return f"{hrs}:{mins:02d}:{secs:02d}.{cs:02d}"

def find_cookie_file() -> Optional[str]:
    base_dir = os.path.dirname(os.path.abspath(__file__))
    possible_cookie_paths = [
        os.path.join(os.getcwd(), "cookies.txt"),
        os.path.join(base_dir, "cookies.txt"),
        os.path.join(base_dir, "..", "cookies.txt"),
        os.path.join(os.getcwd(), "app", "cookies.txt")
    ]
    for p in possible_cookie_paths:
        if os.path.exists(p) and os.path.getsize(p) > 0:
            abs_p = os.path.abspath(p)
            try:
                with open(abs_p, 'r', encoding='utf-8', errors='ignore') as f:
                    first_line = f.readline()
                    if "Netscape" in first_line or "\t" in first_line:
                        return abs_p
            except Exception:
                pass
    return None

def download_youtube_video_native(source_url: str, output_path: str):
    cookie_file = find_cookie_file()
    format_option = 'bv*[height<=1080]+ba/bv*+ba/b'

    base_opts = {
        'format': format_option,
        'merge_output_format': 'mp4',
        'outtmpl': output_path,
        'no_warnings': True,
        'nocheckcertificate': True,
        'overwrites': True,
        'quiet': True,
        'socket_timeout': 30,
        'retries': 10,
        'fragment_retries': 10,
        'writesubtitles': False,
        'writeautomaticsub': False,
        'embedsubtitles': False,
        'postprocessors': [
            {'key': 'FFmpegVideoConvertor', 'preferedformat': 'mp4'}
        ]
    }

    strategies = []
    if cookie_file:
        strategies.append({
            'name': f'File cookies ({os.path.basename(cookie_file)})',
            'opts': {
                'cookiefile': cookie_file,
                'extractor_args': {'youtube': {'player_client': ['web', 'mweb']}}
            }
        })

    strategies.append({
        'name': 'Web Client HD Bypass',
        'opts': {'extractor_args': {'youtube': {'player_client': ['web', 'mweb']}}}
    })
    strategies.append({
        'name': 'Android/iOS Client Bypass',
        'opts': {'extractor_args': {'youtube': {'player_client': ['android', 'ios']}}}
    })
    strategies.append({
        'name': 'Universal Standard Fallback',
        'opts': {'format': 'b/best'}
    })

    last_error = None
    for strat in strategies:
        ydl_opts = {**base_opts}
        ydl_opts.update(strat.get('opts', {}))
        try:
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                ydl.download([source_url])
            if os.path.exists(output_path) and os.path.getsize(output_path) > 0:
                return True
        except Exception as e:
            last_error = e

    err_msg = str(last_error) if last_error else "Unknown download error."
    raise RuntimeError(f"YouTube Download Failed. Error: {err_msg}")

def extract_viral_clips_from_heatmap(source_url: str, clip_duration: int = 30, top_n: int = 5):
    heatmap = extract_youtube_heatmap(source_url)
    if not heatmap:
        return None
    return find_viral_windows_from_heatmap(heatmap, clip_len_s=clip_duration, max_clips=top_n)

def generate_ass_highlight_from_audio(audio_path: str, ass_path: str, play_res_x: int = 1080, play_res_y: int = 1920) -> bool:
    if not HAS_WHISPER:
        return False
    try:
        model = get_whisper_model()
        if not model:
            return False
            
        segments, _ = model.transcribe(
            audio_path,
            beam_size=5,
            language="id",
            vad_filter=True,
            word_timestamps=True
        )
        segments_list = list(segments)
        
        if not segments_list:
            return False

        font_size = 56 if play_res_y == 1080 else 64
        margin_v = 150 if play_res_y == 1080 else 220

        ass_header = (
            "[Script Info]\n"
            "ScriptType: v4.00+\n"
            f"PlayResX: {play_res_x}\n"
            f"PlayResY: {play_res_y}\n\n"
            "[V4+ Styles]\n"
            "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
            f"Style: Default,Arial,{font_size},&H0000FFFF,&H000000FF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,3.5,1,2,50,50,{margin_v},1\n\n"
            "[Events]\n"
            "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
        )

        dialogues = []
        for segment in segments_list:
            words = segment.words
            if not words:
                continue

            chunk_size = 3
            for i in range(0, len(words), chunk_size):
                chunk = words[i:i + chunk_size]
                if not chunk:
                    continue

                for w_idx, active_word in enumerate(chunk):
                    w_start = active_word.start
                    w_end = active_word.end if active_word.end > active_word.start else active_word.start + 0.3

                    text_parts = []
                    for idx, w in enumerate(chunk):
                        clean_w = w.word.strip()
                        if idx == w_idx:
                            text_parts.append(f"{{\\c&H0000FFFF&}}{clean_w}{{\\r}}")
                        else:
                            text_parts.append(clean_w)

                    line_text = " ".join(text_parts)
                    start_str = format_ass_time(w_start)
                    end_str = format_ass_time(w_end)
                    dialogues.append(f"Dialogue: 0,{start_str},{end_str},Default,,0,0,0,,{line_text}")

        if not dialogues:
            return False

        with open(ass_path, "w", encoding="utf-8") as f:
            f.write(ass_header + "\n".join(dialogues) + "\n")

        return True
    except Exception as e:
        print(f"Whisper Error: {e}")
        return False

async def process_smart_clip_task(
    task_id: str, 
    video_path: str, 
    clips_data: list, 
    subtitle_style: str,
    reframe_mode: str
):
    try:
        tasks_db[task_id] = {
            "status": "running",
            "progress": 10,
            "step": "Processing video...",
            "results": []
        }

        generated_results = []
        total_clips = len(clips_data) if clips_data else 1

        if not clips_data:
            clips_data = [{"start": 0, "end": 30}]

        for idx, clip in enumerate(clips_data):
            start = float(clip.get("start", 0))
            end = float(clip.get("end", 30))
            duration = max(1.0, end - start)
            
            uid = uuid.uuid4().hex[:6]
            temp_wav = os.path.join(RESULTS_DIR, f"temp_{idx+1}_{uid}.wav")
            ass_rel_path = os.path.join(RESULTS_DIR, f"sub_{idx+1}_{uid}.ass")
            out_filename = f"clip_{idx+1}_{uid}.mp4"
            out_path = os.path.join(RESULTS_DIR, out_filename)

            extract_wav_cmd = [
                "ffmpeg", "-y",
                "-ss", str(start),
                "-i", video_path,
                "-t", str(duration),
                "-vn", "-acodec", "pcm_s16le",
                "-ar", "16000", "-ac", "1",
                temp_wav
            ]
            await asyncio.to_thread(subprocess.run, extract_wav_cmd, capture_output=True, check=True)

            mode = (reframe_mode or "").lower().strip()
            
            if mode in ["square_1_1", "1_1", "1:1"]:
                play_res_x, play_res_y = 1080, 1080
            elif mode in ["landscape_16_9", "16_9", "16:9", "horizontal"]:
                play_res_x, play_res_y = 1920, 1080
            else:
                play_res_x, play_res_y = 1080, 1920  

            has_ass = await asyncio.to_thread(generate_ass_highlight_from_audio, temp_wav, ass_rel_path, play_res_x, play_res_y)

            if mode in ["blurred_vertical", "blur_9_16"]:
                filter_complex_arg = (
                    "split[v1][v2];"
                    "[v1]scale=1080:1920:force_original_aspect_ratio=increase:flags=lanczos,crop=1080:1920,boxblur=20:10[bg];"
                    "[v2]scale=1080:1920:force_original_aspect_ratio=decrease:flags=lanczos[fg];"
                    "[bg][fg]overlay=(W-w)/2:(H-h)/2,setsar=1[outv]"
                )
            elif mode in ["crop_9_16", "full_9_16", "vertical", "9_16"]:
                filter_complex_arg = (
                    "scale=1080:1920:force_original_aspect_ratio=increase:flags=lanczos+accurate_rnd,"
                    "crop=1080:1920,"
                    "unsharp=5:5:0.8:5:5:0.0,"
                    "setsar=1[outv]"
                )
            elif mode in ["square_1_1", "1_1", "1:1"]:
                filter_complex_arg = (
                    "scale=1080:1080:force_original_aspect_ratio=increase:flags=lanczos+accurate_rnd,"
                    "crop=1080:1080,"
                    "unsharp=3:3:0.6:3:3:0.0,"
                    "setsar=1[outv]"
                )
            elif mode in ["landscape_16_9", "16_9", "16:9", "horizontal"]:
                filter_complex_arg = (
                    "scale=1920:1080:force_original_aspect_ratio=decrease:flags=lanczos+accurate_rnd,"
                    "pad=1920:1080:(ow-iw)/2:(oh-ih)/2,"
                    "unsharp=3:3:0.5:3:3:0.0,"
                    "setsar=1[outv]"
                )
            else:
                filter_complex_arg = (
                    "split[v1][v2];"
                    "[v1]scale=1080:1920:force_original_aspect_ratio=increase:flags=lanczos,crop=1080:1920,boxblur=20:10[bg];"
                    "[v2]scale=1080:1920:force_original_aspect_ratio=decrease:flags=lanczos[fg];"
                    "[bg][fg]overlay=(W-w)/2:(H-h)/2,setsar=1[outv]"
                )

            if has_ass and os.path.exists(ass_rel_path):
                clean_ass_path = os.path.abspath(ass_rel_path).replace("\\", "/").replace(":", "\\:")
                filter_complex_arg += f";[outv]ass='{clean_ass_path}'[final]"
                map_target = "[final]"
            else:
                map_target = "[outv]"

            ffmpeg_final_cmd = [
                "ffmpeg", "-y",
                "-ss", str(start),
                "-i", video_path,
                "-t", str(duration),
                "-filter_complex", filter_complex_arg,
                "-map", map_target,
                "-map", "0:a?",
                "-c:v", "libx264",
                "-preset", "slow",
                "-crf", "16",
                "-pix_fmt", "yuv420p",
                "-movflags", "+faststart",
                "-c:a", "aac",
                "-b:a", "320k",
                out_path
            ]

            res = await asyncio.to_thread(subprocess.run, ffmpeg_final_cmd, capture_output=True, text=True)

            if res.returncode != 0:
                fallback_cmd = [
                    "ffmpeg", "-y",
                    "-ss", str(start),
                    "-i", video_path,
                    "-t", str(duration),
                    "-vf", f"scale={play_res_x}:{play_res_y}:force_original_aspect_ratio=decrease,pad={play_res_x}:{play_res_y}:(ow-iw)/2:(oh-ih)/2,setsar=1",
                    "-c:v", "libx264",
                    "-preset", "medium",
                    "-crf", "16",
                    "-pix_fmt", "yuv420p",
                    "-movflags", "+faststart",
                    "-c:a", "aac",
                    out_path
                ]
                await asyncio.to_thread(subprocess.run, fallback_cmd, check=True)

            if os.path.exists(temp_wav):
                os.remove(temp_wav)
            if os.path.exists(ass_rel_path):
                os.remove(ass_rel_path)

            file_size = os.path.getsize(out_path) if os.path.exists(out_path) else 0

            generated_results.append({
                "id": idx + 1,
                "filename": out_filename,
                "url": f"/results/{out_filename}",
                "download_url": f"/api/download/{out_filename}",
                "start_time": start,
                "end_time": end,
                "size": file_size,
                "subtitle_style": subtitle_style,
                "reframe_mode": reframe_mode
            })

            prog = int(10 + ((idx + 1) / total_clips) * 85)
            tasks_db[task_id]["progress"] = prog
            tasks_db[task_id]["step"] = f"Clip {idx+1} of {total_clips} processed."

        tasks_db[task_id] = {
            "status": "completed",
            "progress": 100,
            "step": "Processing complete! Clips generated successfully.",
            "results": generated_results
        }

    except Exception as e:
        traceback.print_exc()
        tasks_db[task_id] = {
            "status": "failed",
            "progress": 100,
            "step": f"Error: {str(e)}",
            "results": []
        }

@app.get("/api/health")
async def health_check():
    return {"status": "ok"}

@app.get("/api/download/{filename}")
async def download_file(filename: str):
    safe_filename = os.path.basename(filename)
    file_path = os.path.join(RESULTS_DIR, safe_filename)
    
    if not os.path.exists(file_path):
        file_path = os.path.join(PREVIEWS_DIR, safe_filename)
        
    if not os.path.exists(file_path):
        file_path = os.path.join(UPLOADS_DIR, safe_filename)

    if not os.path.exists(file_path):
        raise HTTPException(status_code=404, detail="File not found for download.")

    return FileResponse(
        path=file_path,
        filename=safe_filename,
        media_type="application/octet-stream"
    )

@app.post("/api/smart-clip")
@app.post("/api/smart-clip/")
async def smart_clip(
    background_tasks: BackgroundTasks,
    file: Optional[UploadFile] = File(None),
    source_url: Optional[str] = Form(None),
    gemini_api_key: Optional[str] = Form(""),
    thumbnail_title: Optional[str] = Form("ClipAI"),
    subtitle_style: Optional[str] = Form("bold_yellow"),
    reframe_mode: Optional[str] = Form("blurred_vertical"),
    auto_mode: Optional[str] = Form("false"),
    auto_clip_count: Optional[int] = Form(5),
    auto_clip_len_s: Optional[int] = Form(45),
    start_seconds: Optional[str] = Form(None),
    end_seconds: Optional[str] = Form(None),
    clips: Optional[str] = Form("[]")
):
    task_id = str(uuid.uuid4())
    saved_video_path = os.path.normpath(os.path.join(UPLOADS_DIR, f"source_{task_id[:8]}.mp4"))

    try:
        if file:
            try:
                with open(saved_video_path, "wb") as buffer:
                    await asyncio.to_thread(shutil.copyfileobj, file.file, buffer)
            finally:
                await file.close()
        elif source_url:
            await asyncio.to_thread(download_youtube_video_native, source_url, saved_video_path)
        else:
            raise HTTPException(status_code=400, detail="File or source_url is required")

        parsed_clips = []
        if clips:
            try:
                parsed_clips = json.loads(clips)
            except Exception:
                parsed_clips = []

        if not parsed_clips and start_seconds is not None and end_seconds is not None:
            try:
                s = float(start_seconds)
                e = float(end_seconds)
                if e > s:
                    parsed_clips.append({"start": s, "end": e})
            except ValueError:
                pass

        if str(auto_mode).lower() == "true" or not parsed_clips:
            parsed_clips = []
            if source_url:
                heatmap_clips = extract_viral_clips_from_heatmap(
                    source_url, 
                    clip_duration=auto_clip_len_s or 30, 
                    top_n=auto_clip_count or 5
                )
                if heatmap_clips:
                    parsed_clips = heatmap_clips

            if not parsed_clips:
                count = auto_clip_count or 3
                clip_len = auto_clip_len_s or 30
                for i in range(count):
                    parsed_clips.append({"start": i * clip_len, "end": (i + 1) * clip_len})

        tasks_db[task_id] = {
            "status": "running",
            "progress": 5,
            "step": "Video saved successfully, processing clips...",
            "results": []
        }

        background_tasks.add_task(
            process_smart_clip_task, 
            task_id, 
            saved_video_path, 
            parsed_clips, 
            subtitle_style,
            reframe_mode or "blurred_vertical"
        )

        return {"task_id": task_id}
    except HTTPException as he:
        raise he
    except Exception as e:
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/status/{task_id}")
async def get_task_status(task_id: str):
    if task_id not in tasks_db:
        raise HTTPException(status_code=404, detail="Task ID not found")
    return tasks_db[task_id]

@app.post("/api/suggest-clips")
@app.post("/api/suggest-clips/")
async def suggest_clips(
    file: Optional[UploadFile] = File(None),
    source_url: Optional[str] = Form(None),
    auto_clip_count: Optional[int] = Form(3),
    auto_clip_len_s: Optional[int] = Form(30)
):
    preview_id = uuid.uuid4().hex[:8]
    count = auto_clip_count or 3
    length = auto_clip_len_s or 30

    suggested = []
    if source_url:
        heatmap_clips = extract_viral_clips_from_heatmap(source_url, clip_duration=length, top_n=count)
        if heatmap_clips:
            for i, c in enumerate(heatmap_clips):
                suggested.append({
                    "start": c["start"],
                    "end": c["end"],
                    "reason": f"YouTube Most Replayed Peak #{i+1}",
                    "score": c.get("score", 0.9)
                })

    if not suggested:
        for i in range(count):
            suggested.append({
                "start": i * length,
                "end": (i + 1) * length,
                "reason": f"Potential viral segment #{i+1}",
                "score": round(0.85 + (i * 0.03), 3)
            })

    return {
        "preview_id": preview_id,
        "clips": suggested,
        "subtitle_cues": len(suggested) * 4
    }

@app.get("/api/preview/{preview_id}/{preview_index}")
async def get_preview_video(preview_id: str, preview_index: int, reframe_mode: Optional[str] = "blurred_vertical"):
    preview_filename = f"preview_{preview_id}_{preview_index}.mp4"
    preview_path = os.path.join(PREVIEWS_DIR, preview_filename)

    if not os.path.exists(preview_path):
        ffmpeg_cmd = [
            "ffmpeg", "-y",
            "-f", "lavfi", "-i", "testsrc=size=1080x1920:rate=30",
            "-f", "lavfi", "-i", "sine=frequency=1000:duration=5",
            "-t", "5",
            "-c:v", "libx264", "-crf", "16",
            "-movflags", "+faststart",
            "-c:a", "aac",
            preview_path
        ]
        res = await asyncio.to_thread(subprocess.run, ffmpeg_cmd, capture_output=True, text=True)
        if res.returncode != 0 or not os.path.exists(preview_path):
            raise HTTPException(status_code=500, detail="Failed to generate preview video")

    return FileResponse(preview_path, media_type="video/mp4")

@app.post("/api/merge-clips")
@app.post("/api/merge-clips/")
async def merge_clips(req: MergeClipsRequest):
    if not req.clip_paths:
        raise HTTPException(status_code=400, detail="No clips provided")

    merged_filename = f"merged_{uuid.uuid4().hex[:8]}.mp4"
    merged_video_path = os.path.join(RESULTS_DIR, merged_filename)

    list_file_path = os.path.join(RESULTS_DIR, f"list_{uuid.uuid4().hex[:8]}.txt")
    with open(list_file_path, "w") as f:
        for path in req.clip_paths:
            clean_path = path.replace("\\", "/")
            if clean_path.startswith("results/"):
                clean_path = clean_path.replace("results/", "", 1)
            f.write(f"file '{clean_path}'\n")

    try:
        ffmpeg_cmd = [
            "ffmpeg", "-y",
            "-f", "concat",
            "-safe", "0",
            "-i", list_file_path,
            "-c", "copy",
            "-movflags", "+faststart",
            merged_video_path
        ]
        res = await asyncio.to_thread(subprocess.run, ffmpeg_cmd, capture_output=True, text=True)
        if res.returncode != 0:
            raise RuntimeError(f"Failed to merge clips: {res.stderr}")

        if os.path.exists(list_file_path):
            os.remove(list_file_path)

        return {
            "status": "success", 
            "merged_video_path": f"/results/{merged_filename}",
            "download_url": f"/api/download/{merged_filename}"
        }
    except Exception as e:
        traceback.print_exc()
        if os.path.exists(list_file_path):
            os.remove(list_file_path)
        raise HTTPException(status_code=500, detail=str(e))

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "main:app", 
        host="0.0.0.0", 
        port=8000, 
        reload=True,
        reload_excludes=["uploads/*", "results/*", "previews/*", "*.mp4", "*.wav", "*.srt", "*.ass"]
    )