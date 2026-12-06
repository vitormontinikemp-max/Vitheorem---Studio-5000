import requests

API_KEY = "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"

resposta = requests.get(
    "https://api.groq.com/openai/v1/models",
    headers={"Authorization": f"Bearer {API_KEY}"}
)

for modelo in resposta.json()["data"]:
    print(modelo["id"])