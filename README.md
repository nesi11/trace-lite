# TRACE Lite

Помощник для аналитика банка: загружает CSV с операциями, находит подозрительные и объясняет, почему их стоит проверить. Оценка риска ничего не доказывает, решение принимает человек.

## Запуск

Нужен Python 3.10 или новее.

```
pip install -r requirements.txt
streamlit run app.py
```

Пересчитать `results.csv`: `python make_results.py`

Проверки: `pip install pytest`, затем `python -m pytest`

## Что где лежит

- `app.py`: экран
- `trace/loader.py`: чтение и проверка CSV
- `trace/rules.py`: правила риска, все пороги в начале файла
- `trace/scoring.py`: оценка 0–100 и причины
- `trace/graph.py`: граф связей и найденные схемы
- `data/transactions.csv`: вымышленные данные организаторов
- `data/demo.csv`: наши вымышленные операции для проверки, их создаёт `make_demo.py`

## Библиотеки и ИИ

Streamlit, pandas, NetworkX, Plotly. Код написан с помощью Claude (Claude Code).
