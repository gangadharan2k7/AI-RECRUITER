import certifi
import requests

print(certifi.where())

response = requests.get(
    "https://huggingface.co",
    verify=certifi.where()
)

print(response.status_code)