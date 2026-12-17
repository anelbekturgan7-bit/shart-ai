"""Проверка zero-shot классификации через Hugging Face Inference Providers (hf-inference)."""
import json
import os
import urllib.request

LABELS = ["кредит", "карта", "мошенничество", "коллекторы", "депозит", "страховка", "другое"]
TEXTS = ["С моей карты списали 50 тысяч, я никому код не сообщала, звонили из службы безопасности банка",
         "Коллекторы звонят мне и родственникам каждый день, угрожают",
         "Банк не принимает досрочное погашение кредита и требует комиссию",
         "Картамнан ақша жоғалып кетті, біреу алаяқтық жасады"]
MODELS = ["MoritzLaurer/mDeBERTa-v3-base-xnli-multilingual-nli-2mil7", "MoritzLaurer/ModernBERT-large-zeroshot-v2.0",
          "facebook/bart-large-mnli"]
for m in MODELS:
    print("==", m)
    for t in TEXTS:
        body = json.dumps({"inputs": t, "parameters": {"candidate_labels": LABELS, "hypothesis_template": "Эта жалоба про {}."}}).encode()
        req = urllib.request.Request(f"https://router.huggingface.co/hf-inference/models/{m}", data=body,
                                     headers={"Authorization": f"Bearer {os.environ['HF_TOKEN']}", "Content-Type": "application/json"})
        try:
            r = json.loads(urllib.request.urlopen(req, timeout=60).read())
            top = r[0] if isinstance(r, list) else r
            if isinstance(top, dict) and "labels" in top:
                print(f"  {top['labels'][0]:<14} {top['scores'][0]:.2f} | {t[:50]}")
            else:
                print("  ", str(r)[:200])
        except urllib.error.HTTPError as e:
            print("  HTTP", e.code, e.read()[:200])
            break
