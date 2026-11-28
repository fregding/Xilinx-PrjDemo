# Definitional proc to organize widgets for parameters.
proc init_gui { IPINST } {
  ipgui::add_param $IPINST -name "Component_Name"
  #Adding Page
  set Page_0 [ipgui::add_page $IPINST -name "Page 0"]
  ipgui::add_param $IPINST -name "BASE_ADDR" -parent ${Page_0}
  ipgui::add_param $IPINST -name "CAPTURE_BYTES" -parent ${Page_0}
  ipgui::add_param $IPINST -name "FRAME_COUNT" -parent ${Page_0}


}

proc update_PARAM_VALUE.BASE_ADDR { PARAM_VALUE.BASE_ADDR } {
	# Procedure called to update BASE_ADDR when any of the dependent parameters in the arguments change
}

proc validate_PARAM_VALUE.BASE_ADDR { PARAM_VALUE.BASE_ADDR } {
	# Procedure called to validate BASE_ADDR
	return true
}

proc update_PARAM_VALUE.CAPTURE_BYTES { PARAM_VALUE.CAPTURE_BYTES } {
	# Procedure called to update CAPTURE_BYTES when any of the dependent parameters in the arguments change
}

proc validate_PARAM_VALUE.CAPTURE_BYTES { PARAM_VALUE.CAPTURE_BYTES } {
	# Procedure called to validate CAPTURE_BYTES
	return true
}

proc update_PARAM_VALUE.FRAME_COUNT { PARAM_VALUE.FRAME_COUNT } {
	# Procedure called to update FRAME_COUNT when any of the dependent parameters in the arguments change
}

proc validate_PARAM_VALUE.FRAME_COUNT { PARAM_VALUE.FRAME_COUNT } {
	# Procedure called to validate FRAME_COUNT
	return true
}


proc update_MODELPARAM_VALUE.BASE_ADDR { MODELPARAM_VALUE.BASE_ADDR PARAM_VALUE.BASE_ADDR } {
	# Procedure called to set VHDL generic/Verilog parameter value(s) based on TCL parameter value
	set_property value [get_property value ${PARAM_VALUE.BASE_ADDR}] ${MODELPARAM_VALUE.BASE_ADDR}
}

proc update_MODELPARAM_VALUE.CAPTURE_BYTES { MODELPARAM_VALUE.CAPTURE_BYTES PARAM_VALUE.CAPTURE_BYTES } {
	# Procedure called to set VHDL generic/Verilog parameter value(s) based on TCL parameter value
	set_property value [get_property value ${PARAM_VALUE.CAPTURE_BYTES}] ${MODELPARAM_VALUE.CAPTURE_BYTES}
}

proc update_MODELPARAM_VALUE.FRAME_COUNT { MODELPARAM_VALUE.FRAME_COUNT PARAM_VALUE.FRAME_COUNT } {
	# Procedure called to set VHDL generic/Verilog parameter value(s) based on TCL parameter value
	set_property value [get_property value ${PARAM_VALUE.FRAME_COUNT}] ${MODELPARAM_VALUE.FRAME_COUNT}
}

