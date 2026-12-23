.PHONY: run test check
run:
	python3 app.py
test:
	python3 -m unittest discover -s tests
check:
	python3 -m compileall -q app.py tnhr tests
	python3 scripts/check_colours.py
	python3 -m unittest discover -s tests
