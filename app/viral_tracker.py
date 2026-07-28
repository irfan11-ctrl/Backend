import yt_dlp
import numpy as np

def extract_youtube_heatmap(video_url: str):
    """
    Mengekstrak data Heatmap (Most Replayed) langsung dari player response YouTube.
    Mengembalikan list of dicts: [{'start': float, 'end': float, 'score': float}]
    """
    ydl_opts = {
        'quiet': True,
        'skip_download': True,
        'no_warnings': True,
    }
    
    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(video_url, download=False)
            heatmap_data = info.get('heatmap')
            
            if not heatmap_data:
                print("Heatmap tidak ditemukan pada video ini (mungkin video baru/sepi penonton).")
                return None
            
            parsed_heatmap = []
            for point in heatmap_data:
                parsed_heatmap.append({
                    'start': float(point.get('start_time', 0)),
                    'end': float(point.get('end_time', 0)),
                    'score': float(point.get('value', 0.0))
                })
            
            return parsed_heatmap
    except Exception as e:
        print(f"Error extracting heatmap: {e}")
        return None

def find_viral_windows_from_heatmap(heatmap: list, clip_len_s: int = 45, max_clips: int = 5):
    """
    Mengelompokkan poin-poin heatmap menjadi window durasi `clip_len_s` 
    berdasarkan skor rata-rata tertinggi, lalu menghindari overlapping.
    """
    if not heatmap:
        return []

    video_duration = heatmap[-1]['end']
    step_s = 5
    candidates = []
    current_start = 0.0
    while current_start + clip_len_s <= video_duration:
        current_end = current_start + clip_len_s
        scores_in_window = [
            pt['score'] for pt in heatmap 
            if pt['start'] >= current_start and pt['end'] <= current_end
        ]
        
        avg_score = float(np.mean(scores_in_window)) if scores_in_window else 0.0
        
        candidates.append({
            'start': current_start,
            'end': current_end,
            'score': avg_score,
            'reason': f"Heatmap Peak Attention (Score: {int(avg_score * 100)}%)"
        })
        
        current_start += step_s
        
    candidates.sort(key=lambda x: x['score'], reverse=True)
    selected_clips = []
    for cand in candidates:
        overlap = False
        for selected in selected_clips:
            if not (cand['end'] <= selected['start'] or cand['start'] >= selected['end']):
                overlap = True
                break
        
        if not overlap:
            selected_clips.append(cand)
            if len(selected_clips) >= max_clips:
                break
                
    selected_clips.sort(key=lambda x: x['start'])
    return selected_clips