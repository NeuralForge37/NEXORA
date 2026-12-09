# Postman Koleksiyonları (`postman/`)

FastAPI OpenAPI 3.1 şemasından otomatik senkronize edilen, sıfır gizli bilgi içeren Postman v2.1 dosyaları:

- [`NEXORA_API_v1.postman_collection.json`](./NEXORA_API_v1.postman_collection.json) — Tüm `/api/v1` uç noktaları etiket bazlı klasörlenmiş, Bearer `{{access_token}}` ve `X-Organization-ID: {{organization_id}}` değişkenleriyle hazır.
- [`NEXORA_Local.postman_environment.json`](./NEXORA_Local.postman_environment.json) — Yerel geliştirme ortamı şablonu (`http://127.0.0.1:8000`, boş token değişkenleri).
- [`generate_postman.py`](./generate_postman.py) — API şeması değiştiğinde koleksiyonu yeniden üretmek için kullanılan yardımcı betik (`.\backend\.venv\Scripts\python.exe postman/generate_postman.py`).
