import urllib.request
import os

print("Testing download...")
url = "https://eoimages.gsfc.nasa.gov/images/imagerecords/57000/57747/cloud_combined_2048.jpg"
try:
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
    with urllib.request.urlopen(req, timeout=10) as resp:
        data = resp.read()
        print(f"Downloaded {len(data)} bytes")
except Exception as e:
    print("Error:", e)
