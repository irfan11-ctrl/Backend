import subprocess
import re
from youtube_transcript_api import YouTubeTranscriptApi

def ambil_id_video(url):
    """Mengekstrak ID video dari berbagai format URL YouTube."""
    pola = r'(?:https?://)?(?:www\.)?(?:youtube\.com/(?:[^/]+/.+/|(?:v|e(?:mbed)?)/|.*[?&]v=)|youtu\.be/)([^"&?/\s]{11})'
    cocok = re.search(pola, url)
    return cocok.group(1) if cocok else None

def dapatkan_transkrip_youtube(url):
    """Mengambil subtitle/transkrip asli dari YouTube berdasarkan URL."""
    video_id = ambil_id_video(url)
    if not video_id:
        print("URL YouTube tidak valid.")
        return None
    
    try:
        # Mencoba mengambil transkrip dalam bahasa Indonesia
        srt = YouTubeTranscriptApi.get_transcript(video_id, languages=['id'])
        teks_penuh = ""
        for entry in srt:
            waktu = int(entry['start'])
            teks_penuh += f"[{waktu}] {entry['text']}\n"
        return teks_penuh
    except Exception as e:
        print(f"Gagal mengambil transkrip otomatis: {e}")
        return None

def download_potongan_presisi(url, start_detik, end_detik, output_path="temp/potongan_mentah.mp4"):
    """Mendownload segmen video tertentu langsung dari server YouTube (Sangat Cepat & Hemat Kuota)."""
    print(f"Mendownload segmen: {start_detik}s hingga {end_detik}s...")
    
    perintah = [
        'yt-dlp',
        '--external-downloader', 'ffmpeg',
        '--external-downloader-args', f"ffmpeg_i:-ss {start_detik} -to {end_detik}",
        '-f', 'bv*[ext=mp4]+ba[ext=m4a]/b[ext=mp4]',
        '--merge-output-format', 'mp4',
        url,
        '-o', output_path,
        '--force-overwrites'
    ]
    
    subprocess.run(perintah, check=True)
    return output_path