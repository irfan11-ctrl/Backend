import os
import subprocess
WhisperModel = None

def extract_audio(video_path: str, audio_output_path: str):
    """Mengekstrak audio murni dari segmen video menggunakan FFmpeg"""
    cmd = [
        "ffmpeg", "-y",
        "-i", video_path,
        "-vn",
        "-acodec", "pcm_s16le",
        "-ar", "16000",
        "-ac", "1",
        audio_output_path
    ]
    subprocess.run(cmd, check=True, capture_output=True)

def generate_srt_subtitles(video_path: str, srt_output_path: str, model_size: str = "base"):
    """Mentranskrip audio menjadi file .srt dengan timestamp presisi per kata"""
    audio_temp = video_path + ".wav"
    
    try:
        # 1. Ekstrak audio terlebih dahulu
        extract_audio(video_path, audio_temp)
        
        # 2. Jalankan Whisper Model (Otomatis menggunakan GPU jika ada, atau CPU)
        model = WhisperModel(model_size, device="cpu", compute_type="int8")
        segments, info = model.transcribe(audio_temp, beam_size=5, word_timestamps=True)
        
        # 3. Tulis data transkripsi ke format file SRT
        with open(srt_output_path, "w", encoding="utf-8") as f:
            idx = 1
            for segment in segments:
                for word in segment.words:
                    # Konversi detik ke format SRT (HH:MM:SS,mmm)
                    start_time = format_timestamp(word.start)
                    end_time = format_timestamp(word.end)
                    text = word.word.strip().upper()  # Kapitalisasi otomatis agar estetik
                    
                    f.write(f"{idx}\n")
                    f.write(f"{start_time} --> {end_time}\n")
                    f.write(f"{text}\n\n")
                    idx += 1
                    
    finally:
        if os.path.exists(audio_temp):
            os.remove(audio_temp)

def format_timestamp(seconds: float) -> str:
    """Helper untuk mengubah format detik ke format SRT timestamp"""
    hrs = int(seconds // 3600)
    mins = int((seconds % 3600) // 60)
    secs = int(seconds % 60)
    msecs = int((seconds - int(seconds)) * 1000)
    return f"{hrs:02d}:{mins:02d}:{secs:02d},{msecs:03d}"