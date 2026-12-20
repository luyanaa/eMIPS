# Run relative to the project folder
load_fabric
run_fab
compile_design ./user_design/seq4_counter.v
run_simulation fst ./user_design/seq4_counter.bin
exit
