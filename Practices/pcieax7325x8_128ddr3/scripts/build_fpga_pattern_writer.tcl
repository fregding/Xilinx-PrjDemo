set project_file [file normalize [lindex $argv 0]]
set project_dir [file dirname $project_file]
open_project $project_file

set synth_run [get_runs synth_2]
set_property AUTO_INCREMENTAL_CHECKPOINT 0 $synth_run
set_property INCREMENTAL_CHECKPOINT {} $synth_run
reset_run $synth_run
launch_runs $synth_run -jobs 8
wait_on_run $synth_run
set synth_status [get_property STATUS $synth_run]
puts "synth_2 status: $synth_status"
if {![string match "*Complete!*" $synth_status]} {
    error "Synthesis did not complete successfully: $synth_status"
}

open_run $synth_run
set report_dir [file join $project_dir PCIe.runs synth_2]
report_timing_summary -file [file join $report_dir pattern_writer_timing_summary.rpt]
report_drc -file [file join $report_dir pattern_writer_drc.rpt]
close_design
close_project
exit
