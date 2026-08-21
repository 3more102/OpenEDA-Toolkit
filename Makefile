.PHONY: info lint stats netlist liberty sta sta3 flow flow2 flow3 pdk-check sky130-detect test

info:
	PYTHONPATH=src python -m openeda info

lint:
	PYTHONPATH=src python -m openeda lint examples/counter.sv

stats:
	PYTHONPATH=src python -m openeda stats examples/counter.sv

netlist:
	PYTHONPATH=src python -m openeda netlist examples/comb_netlist.json --show-order

liberty:
	PYTHONPATH=src python -m openeda liberty-import examples/mini_cells.lib --show-cells

sta:
	PYTHONPATH=src python -m openeda sta examples/comb_netlist.json --lib examples/timing_lib.json --sdc examples/constraints.sdc --wire-delay 0.01

sta3:
	PYTHONPATH=src python -m openeda sta examples/seq_netlist.json --lib examples/mini_cells.lib --sdc examples/seq_constraints.sdc --wire-delay 0.01 --wire-delay-min 0.01

flow:
	PYTHONPATH=src python -m openeda flow examples/project.json

flow2:
	PYTHONPATH=src python -m openeda flow examples/project_phase2.json

flow3:
	PYTHONPATH=src python -m openeda flow examples/project_phase3.json

test:
	PYTHONPATH=src python -m unittest discover -s tests -v


pdk-check:
	PYTHONPATH=src python -m openeda pdk-check examples/full/pdk.json

sky130-detect:
	PYTHONPATH=src python -m openeda sky130-detect

atpg:
	PYTHONPATH=src python -m openeda atpg examples/comb_netlist.json --min-coverage 100 -o build/atpg.json

saif:
	PYTHONPATH=src python -m openeda saif-info examples/full/activity.saif --frequency 100000000

variation:
	PYTHONPATH=src python -m openeda sta examples/crpr_netlist.json --lib examples/mini_cells.lib --sdc examples/crpr_constraints.sdc --crpr --aocv examples/aocv.json
