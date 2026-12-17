# Shart AI · жалобы клиентов банков (n8n)

Telegram-бот Shart AI принимает жалобу (текст или голос), n8n ведет ее дальше.

```
Telegram (текст / голос)
  → Iris-ASR (Hugging Face, локально): голос → текст, RU/KZ
  → mDeBERTa zero-shot (Hugging Face, локально) + правило «мошенничество»: категория
  → n8n Webhook
      → Gemini: резюме, черновик ответа, срочность, вторая оценка категории
      → гибрид: уверенная модель HF (≥ 0.6) важнее, иначе категория от LLM
      → Google Sheets: реестр обращений
      → если «мошенничество»: уведомление ответственному в Telegram
      → ответ боту: номер, категория, кратко
```

Классификатор на 8 тестовых жалобах RU/KZ: 6/8 одной моделью, 8/8 с правилом для мошенничества (`n8n/test_zeroshot.py`).

## Настройка (один раз)
1. **Google Sheets:** новая таблица, лист `Жалобы`, первая строка из `complaints_sheet_header.csv`.
2. **n8n** (n8n.io cloud или Docker): Workflows → Import from file → `complaints_workflow.json`.
3. В узле **Настройки** впишите свой секрет (любая длинная строка) и свой Telegram ID (бот покажет его по /myid).
4. Подключите учетные данные: **Google Gemini** (API key из AI Studio), **Google Sheets** (вход через Google), **Telegram** (токен бота). В узле Sheets вставьте ссылку на таблицу.
5. Включите workflow (Active) и скопируйте **Production URL** узла Webhook.
6. В GitHub → Settings → Secrets → Actions добавьте `N8N_COMPLAINTS_URL` (этот URL) и `N8N_SECRET` (тот же секрет).

Только синтетические жалобы: Gemini free tier и облачный n8n не для реальных персональных данных.
