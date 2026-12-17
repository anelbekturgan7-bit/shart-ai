"""Проверка локальной zero-shot классификации жалоб (bot/classify.py) на примерах RU/KZ."""
import sys
import time

sys.path.insert(0, "bot")
import classify  # noqa: E402

CASES = [("С моей карты списали 50 тысяч, я никому код не сообщала, звонили якобы из службы безопасности", "мошенничество"),
         ("Коллекторы звонят мне и родственникам каждый день, угрожают", "коллекторы"),
         ("Банк не принимает досрочное погашение кредита и требует комиссию", "кредит"),
         ("Карту заблокировали без объяснений, не могу снять зарплату", "карта"),
         ("Не выплачивают вознаграждение по вкладу, хотя срок депозита закончился", "депозит"),
         ("Навязали страховку при оформлении кредита и не возвращают деньги", "страховка"),
         ("Картамнан ақша жоғалып кетті, біреу алаяқтық жасады", "мошенничество"),
         ("Коллекторлар күнде қоңырау шалып, қорқытады", "коллекторы")]
try:
    import transformers, torch
    print("transformers", transformers.__version__, "torch", torch.__version__)
    from transformers.models.deberta_v2 import modeling_deberta_v2  # noqa
    print("deberta import ok")
except Exception as e:
    import traceback; traceback.print_exc()
classify.start_loading()
while classify.state() == "loading":
    time.sleep(1)
print("state:", classify.state())
ok = 0
for text, exp in CASES:
    t = time.time()
    r = classify.classify(text)
    hit = r.get("category") == exp
    ok += hit
    print(f"{'OK ' if hit else 'MISS'} {str(r.get('category')):<14} {r.get('score')} (ожидалось {exp}) {time.time()-t:.2f}s | {text[:45]}")
print(f"accuracy {ok}/{len(CASES)}")
