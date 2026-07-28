import traceback
try:
    import sys
    import importlib.util as u
    print('python:', sys.executable)
    print('moviepy spec', u.find_spec('moviepy'))
    print('moviepy.editor spec', u.find_spec('moviepy.editor'))
    from moviepy import VideoFileClip, TextClip, CompositeVideoClip, ColorClip
    print('imported from moviepy:', VideoFileClip, TextClip, CompositeVideoClip, ColorClip)
except Exception:
    traceback.print_exc()
