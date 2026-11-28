set project_file [file normalize [lindex $argv 0]]
set project_dir [file dirname $project_file]

open_project $project_file

set synth_run [get_runs synth_2]
set synth_status [get_property STATUS $synth_run]
if {![string match "*Complete!*" $synth_status]} {
    error "synth_2 is not complete: $synth_status"
}

set impl_run [get_runs impl_3]
set_property AUTO_INCREMENTAL_CHECKPOINT 0 $impl_run
reset_run $impl_run
launch_runs $impl_run -to_step write_bitstream -jobs 8
wait_on_run $impl_run

set impl_status [get_property STATUS $impl_run]
puts "impl_3 status: $impl_status"
if {![string match "*Complete!*" $impl_status]} {
    error "Implementation did not complete successfully: $impl_status"
}

open_run $impl_run
set report_dir [file join $project_dir PCIe.runs impl_3]
report_timing_summary -file [file join $report_dir pattern_writer_timing_summary_postroute.rpt]
report_drc -file [file join $report_dir pattern_writer_drc_postroute.rpt]
report_cdc -file [file join $report_dir pattern_writer_cdc_postroute.rpt]
report_clock_interaction -file [file join $report_dir pattern_writer_clock_interaction.rpt]
close_design
close_project
exit
