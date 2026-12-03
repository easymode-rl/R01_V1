import json
def encode(obj):return json.dumps(obj,separators=(',',':'),sort_keys=True).encode()
