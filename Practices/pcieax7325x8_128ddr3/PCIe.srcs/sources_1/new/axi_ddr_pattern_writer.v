`timescale 1ns / 1ps

module axi_ddr_pattern_writer #(
    parameter [63:0] BASE_ADDR = 64'h0000_0000_8000_0000,
    parameter integer CAPTURE_BYTES = 4 * 1024 * 1024,
    parameter integer FRAME_COUNT = 4
) (
    (* X_INTERFACE_INFO = "xilinx.com:signal:clock:1.0 aclk CLK" *)
    (* X_INTERFACE_PARAMETER = "XIL_INTERFACENAME aclk, ASSOCIATED_BUSIF M_AXI, ASSOCIATED_RESET aresetn, FREQ_HZ 200000000" *)
    input  wire         aclk,
    input  wire         aresetn,
    input  wire         start,

    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 M_AXI AWID" *)
    output wire [0:0]   m_axi_awid,
    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 M_AXI AWADDR" *)
    (* X_INTERFACE_PARAMETER = "XIL_INTERFACENAME M_AXI, DATA_WIDTH 128, PROTOCOL AXI4, FREQ_HZ 200000000, ID_WIDTH 1, ADDR_WIDTH 64, AWUSER_WIDTH 0, ARUSER_WIDTH 0, WUSER_WIDTH 0, RUSER_WIDTH 0, BUSER_WIDTH 0" *)
    output wire [63:0]  m_axi_awaddr,
    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 M_AXI AWLEN" *)
    output wire [7:0]   m_axi_awlen,
    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 M_AXI AWSIZE" *)
    output wire [2:0]   m_axi_awsize,
    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 M_AXI AWBURST" *)
    output wire [1:0]   m_axi_awburst,
    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 M_AXI AWLOCK" *)
    output wire [0:0]   m_axi_awlock,
    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 M_AXI AWCACHE" *)
    output wire [3:0]   m_axi_awcache,
    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 M_AXI AWPROT" *)
    output wire [2:0]   m_axi_awprot,
    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 M_AXI AWQOS" *)
    output wire [3:0]   m_axi_awqos,
    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 M_AXI AWREGION" *)
    output wire [3:0]   m_axi_awregion,
    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 M_AXI AWVALID" *)
    output wire         m_axi_awvalid,
    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 M_AXI AWREADY" *)
    input  wire         m_axi_awready,

    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 M_AXI WDATA" *)
    output wire [127:0] m_axi_wdata,
    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 M_AXI WSTRB" *)
    output wire [15:0]  m_axi_wstrb,
    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 M_AXI WLAST" *)
    output wire         m_axi_wlast,
    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 M_AXI WVALID" *)
    output wire         m_axi_wvalid,
    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 M_AXI WREADY" *)
    input  wire         m_axi_wready,

    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 M_AXI BID" *)
    input  wire [0:0]   m_axi_bid,
    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 M_AXI BRESP" *)
    input  wire [1:0]   m_axi_bresp,
    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 M_AXI BVALID" *)
    input  wire         m_axi_bvalid,
    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 M_AXI BREADY" *)
    output wire         m_axi_bready,

    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 M_AXI ARID" *)
    output wire [0:0]   m_axi_arid,
    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 M_AXI ARADDR" *)
    output wire [63:0]  m_axi_araddr,
    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 M_AXI ARLEN" *)
    output wire [7:0]   m_axi_arlen,
    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 M_AXI ARSIZE" *)
    output wire [2:0]   m_axi_arsize,
    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 M_AXI ARBURST" *)
    output wire [1:0]   m_axi_arburst,
    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 M_AXI ARLOCK" *)
    output wire [0:0]   m_axi_arlock,
    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 M_AXI ARCACHE" *)
    output wire [3:0]   m_axi_arcache,
    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 M_AXI ARPROT" *)
    output wire [2:0]   m_axi_arprot,
    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 M_AXI ARQOS" *)
    output wire [3:0]   m_axi_arqos,
    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 M_AXI ARREGION" *)
    output wire [3:0]   m_axi_arregion,
    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 M_AXI ARVALID" *)
    output wire         m_axi_arvalid,
    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 M_AXI ARREADY" *)
    input  wire         m_axi_arready,

    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 M_AXI RDATA" *)
    input  wire [127:0] m_axi_rdata,
    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 M_AXI RID" *)
    input  wire [0:0]   m_axi_rid,
    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 M_AXI RRESP" *)
    input  wire [1:0]   m_axi_rresp,
    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 M_AXI RLAST" *)
    input  wire         m_axi_rlast,
    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 M_AXI RVALID" *)
    input  wire         m_axi_rvalid,
    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 M_AXI RREADY" *)
    output wire         m_axi_rready,

    output wire [2:0]   dbg_state,
    output wire         dbg_done,
    output wire         dbg_error,
    output wire         dbg_awvalid,
    output wire         dbg_awready,
    output wire         dbg_wvalid,
    output wire         dbg_wready,
    output wire         dbg_bvalid
);

    localparam integer BYTES_PER_BEAT = 16;
    localparam integer BEATS_PER_BURST = 256;
    localparam integer TOTAL_BEATS = CAPTURE_BYTES / BYTES_PER_BEAT;
    localparam integer TOTAL_BURSTS = TOTAL_BEATS / BEATS_PER_BURST;
    localparam [2:0] LAST_FRAME = FRAME_COUNT - 1;
    localparam [2:0] ST_IDLE = 3'd0;
    localparam [2:0] ST_AW   = 3'd1;
    localparam [2:0] ST_W    = 3'd2;
    localparam [2:0] ST_B    = 3'd3;
    localparam [2:0] ST_DONE = 3'd4;

    reg [2:0] state;
    reg [9:0] burst_index;
    reg [2:0] frame_index;
    reg [7:0] beat_in_burst;
    reg [17:0] word_index;
    reg done;
    reg error;

    wire [15:0] sample0 = {word_index[12:0], 3'b000} + frame_index;

    assign m_axi_awid = 1'b0;
    assign m_axi_awaddr = BASE_ADDR + (frame_index * CAPTURE_BYTES) +
                          {42'd0, burst_index, 12'd0};
    assign m_axi_awlen = 8'hFF;
    assign m_axi_awsize = 3'b100;
    assign m_axi_awburst = 2'b01;
    assign m_axi_awlock = 1'b0;
    assign m_axi_awcache = 4'b0011;
    assign m_axi_awprot = 3'b000;
    assign m_axi_awqos = 4'b0000;
    assign m_axi_awregion = 4'b0000;
    assign m_axi_awvalid = (state == ST_AW);

    assign m_axi_wdata = {
        sample0 + 16'd7, sample0 + 16'd6,
        sample0 + 16'd5, sample0 + 16'd4,
        sample0 + 16'd3, sample0 + 16'd2,
        sample0 + 16'd1, sample0
    };
    assign m_axi_wstrb = 16'hFFFF;
    assign m_axi_wlast = (beat_in_burst == 8'hFF);
    assign m_axi_wvalid = (state == ST_W);
    assign m_axi_bready = (state == ST_B);

    assign m_axi_arid = 1'b0;
    assign m_axi_araddr = 64'd0;
    assign m_axi_arlen = 8'd0;
    assign m_axi_arsize = 3'b100;
    assign m_axi_arburst = 2'b01;
    assign m_axi_arlock = 1'b0;
    assign m_axi_arcache = 4'b0000;
    assign m_axi_arprot = 3'b000;
    assign m_axi_arqos = 4'b0000;
    assign m_axi_arregion = 4'b0000;
    assign m_axi_arvalid = 1'b0;
    assign m_axi_rready = 1'b1;

    assign dbg_state = state;
    assign dbg_done = done;
    assign dbg_error = error;
    assign dbg_awvalid = m_axi_awvalid;
    assign dbg_awready = m_axi_awready;
    assign dbg_wvalid = m_axi_wvalid;
    assign dbg_wready = m_axi_wready;
    assign dbg_bvalid = m_axi_bvalid;

    always @(posedge aclk) begin
        if (!aresetn) begin
            state <= ST_IDLE;
            burst_index <= 10'd0;
            frame_index <= 3'd0;
            beat_in_burst <= 8'd0;
            word_index <= 18'd0;
            done <= 1'b0;
            error <= 1'b0;
        end else begin
            case (state)
                ST_IDLE: begin
                    if (start) begin
                        burst_index <= 10'd0;
                        frame_index <= 3'd0;
                        beat_in_burst <= 8'd0;
                        word_index <= 18'd0;
                        done <= 1'b0;
                        error <= 1'b0;
                        state <= ST_AW;
                    end
                end
                ST_AW: begin
                    if (m_axi_awvalid && m_axi_awready)
                        state <= ST_W;
                end
                ST_W: begin
                    if (m_axi_wvalid && m_axi_wready) begin
                        word_index <= word_index + 1'b1;
                        if (beat_in_burst == 8'hFF)
                            state <= ST_B;
                        else
                            beat_in_burst <= beat_in_burst + 1'b1;
                    end
                end
                ST_B: begin
                    if (m_axi_bvalid && m_axi_bready) begin
                        if (m_axi_bresp != 2'b00 || m_axi_bid != 1'b0)
                            error <= 1'b1;
                        if (burst_index == TOTAL_BURSTS - 1) begin
                            if (frame_index == LAST_FRAME) begin
                                done <= 1'b1;
                                state <= ST_DONE;
                            end else begin
                                frame_index <= frame_index + 1'b1;
                                burst_index <= 10'd0;
                                beat_in_burst <= 8'd0;
                                word_index <= 18'd0;
                                state <= ST_AW;
                            end
                        end else begin
                            burst_index <= burst_index + 1'b1;
                            beat_in_burst <= 8'd0;
                            state <= ST_AW;
                        end
                    end
                end
                ST_DONE: state <= ST_DONE;
                default: state <= ST_IDLE;
            endcase
        end
    end

endmodule
