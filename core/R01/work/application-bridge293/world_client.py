import weakref
LIVE=weakref.WeakSet()

def close_all():
 for obj in list(LIVE):obj.close()
