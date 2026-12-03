import hashlib
from ide_component_discovery import IDE, Motor, behavior, components, load_native_executor
MASTER = 148290573

def sha(data):
    return hashlib.sha256(data).hexdigest()

def seed(domain, n):
    return int(sha(f"{MASTER}/{domain}/{n}".encode())[:15], 16)
