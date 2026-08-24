.PHONY: install plan app test

install:
	python3 -m venv .venv
	.venv/bin/pip install -r requirements.txt

plan:
	.venv/bin/python -m src.pipeline plan

app:
	.venv/bin/streamlit run app.py

test:
	.venv/bin/pytest -q
