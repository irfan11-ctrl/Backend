import traceback
try:
    import importlib.util as u
    import sys
    print(sys.executable)
    print('moviepy spec', u.find_spec('moviepy'))
    print('moviepy.editor spec', u.find_spec('moviepy.editor'))
    import moviepy.editor as m
    print('VideoFileClip', m.VideoFileClip)
    print('TextClip', m.TextClip)
except Exception:
    traceback.print_exc()
