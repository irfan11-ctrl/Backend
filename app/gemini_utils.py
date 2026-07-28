import json
from google import genai
from google.genai import types

def analisis_momen_terbaik(transkrip_teks, api_key):
    """Menggunakan Gemini 1.5 Flash untuk mencari momen potensial viral berdasarkan transkrip."""
    client = genai.Client(api_key=api_key)
    
    prompt = f"""
    Anda adalah editor video profesional untuk YouTube Shorts dan TikTok.
    Tugas Anda adalah menganalisis transkrip teks video podcast di bawah ini dan memilih 1 momen terbaik (lucu, berbobot, atau kontroversial) yang paling berpotensi viral.
    Durasi momen pilihan wajib berada di antara 30 hingga 50 detik.
    
    Kembalikan hasil akhir HANYA dalam format JSON murni dengan struktur berikut tanpa teks tambahan:
    {{
        "judul": "Judul Shorts yang Clickbait dan Menarik",
        "start_detik": 120,
        "end_detik": 165,
        "alasan": "Alasan singkat pemilihan momen"
    }}
    
    Berikut adalah teks transkripnya:
    {transkrip_teks}
    """
    
    try:
        response = client.models.generate_content(
            model='gemini-1.5-flash',
            contents=prompt,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                temperature=0.3 # Diatur rendah agar Gemini patuh pada struktur JSON
            )
        )
        return json.loads(response.text)
    except Exception as e:
        print(f"Gagal menganalisis dengan Gemini: {e}")
        return None