import requests
import time
import sys

BASE_URL = "http://127.0.0.1:8000/api/v1"

# SIMULASI SEAKAN USER MEMILIH POTONGAN DETIK 15 SAMPAI DETIK 45 DI FRONTEND
payload = {
    "video_url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
    "start_time": 15.0,
    "end_time": 45.0
}

def run_test():
    print("🚀 [Client] Mengirim permintaan potong manual ke API...")
    try:
        response = requests.post(f"{BASE_URL}/process-link", json=payload)
        if response.status_code != 201:
            print(f"❌ Gagal memicu API: {response.text}")
            sys.exit(1)
            
        job_id = response.json().get("job_id")
        print(f"✅ Masuk antrean! Job ID: {job_id}")
        
        while True:
            status_res = requests.get(f"{BASE_URL}/status/{job_id}")
            if status_res.status_code != 200:
                print(f"❌ Gagal mengambil status: {status_res.text}")
                break
                
            data = status_res.json()
            current_status = data.get("status")
            print(f"🔄 [Status Backend]: {current_status.upper()}")
            
            if current_status == "complete":
                output = data.get("output", {})
                print("\n" + "="*60)
                print("🎉 KLIP MANUAL BERHASIL DISELESAIKAN!")
                print("="*60)
                print(f"⏱️  Rentang Durasi   : {output.get('time_range')}")
                print(f"📁 Lokasi File Video : {output.get('saved_at')}")
                print("="*60 + "\n")
                break
            elif current_status == "failed":
                print("\n❌ Proses gagal di sisi worker.\n")
                break
                
            time.sleep(5)
    except requests.exceptions.ConnectionError:
        print("\n❌ Hubungan ke FastAPI terputus. Pastikan uvicorn menyala.\n")

if __name__ == "__main__":
    run_test()