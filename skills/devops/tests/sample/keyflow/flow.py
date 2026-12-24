"""The sample's key flow: a person saves a note and finds it again."""
import json
import os
import ssl
import sys
import time
import urllib.request

tls = ssl.create_default_context(cadata=os.environ.get("CA_PEM") or None)
note = f"note {time.time()}"


def call(data=None):
    return json.load(urllib.request.urlopen(os.environ["BASE_URL"], data, timeout=10, context=tls))


call(note.encode())
if note not in call()["notes"]:
    sys.exit("KEY FLOW FAILED: a saved note is not shown")
print("1 key flow passed", flush=True)
