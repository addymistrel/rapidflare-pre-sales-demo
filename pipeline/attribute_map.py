"""Attribute dictionary: raw datasheet attribute -> normalised catalog column.

Each entry: raw attribute name (exactly as printed in the datasheet table) ->
    (column, parser, unit, group, description)

Parsers (see normalize.py):
    text    keep the string as-is
    num     first number in the string ("2,048" -> 2048, "275 TOPS" -> 275)
    range   "15–60 W" -> min/max columns (<column>_min / <column>_max)
    bool    "Yes"/"No" -> True/False
    list    comma-separated list, kept as a "; "-joined string
    gbe     "1GbE" / "25GbE" -> Gb/s number

Anything not listed here is still captured in the Specs sheet and gets an
auto-generated column; the QA log flags it so the map can be extended.
"""

# The order here is the column order of the Products sheet.
ATTRIBUTE_MAP = {
    # ---- Identity -----------------------------------------------------------
    "Manufacturer": ("manufacturer", "text", None, "Identity", "Company that makes the product"),
    "Device Type": ("device_type", "text", None, "Identity", "System-on-Module / Developer Kit / Board Kit"),
    "Product Line": ("product_line", "text", None, "Identity", "Vendor product line or series"),
    "Lifecycle Status": ("lifecycle_status", "text", None, "Identity", "Active / EOL"),
    "Compute Platforms": ("platform", "text", None, "Compatibility", "NVIDIA Jetson or NVIDIA IGX"),
    "Compute Module Families": ("module_family", "text", None, "Compatibility", "Jetson/IGX module family the product is built on"),
    "Compute Modules": ("compute_module", "text", None, "Compatibility", "Exact module inside a partner system"),
    "SDK Support": ("sdk_support", "text", None, "Software", "JetPack version shipped/supported"),
    # ---- Compute ------------------------------------------------------------
    "GPU Architecture": ("gpu_architecture", "text", None, "Compute", "Maxwell / Pascal / Volta / Ampere / Blackwell"),
    "GPU CUDA Cores": ("cuda_cores", "num", "cores", "Compute", "Number of CUDA cores"),
    "Tensor Cores": ("tensor_cores", "num", "cores", "Compute", "Number of Tensor cores"),
    "CPU Cores": ("cpu_cores", "num", "cores", "Compute", "Number of CPU cores"),
    "NVDLA Engines": ("nvdla_engines", "num", "engines", "Compute", "Deep-learning accelerator engines"),
    # ---- Performance --------------------------------------------------------
    "Max AI Performance (TOPS)": ("ai_tops", "num", "TOPS", "Performance", "Peak AI performance, base mode. Check ai_perf_basis before comparing"),
    "Max AI Performance, Super mode (TOPS)": ("ai_tops_super", "num", "TOPS", "Performance", "Peak AI performance in Super mode"),
    "AI Performance Basis": ("ai_perf_basis", "text", None, "Performance", "Precision/sparsity the TOPS figure is quoted in"),
    "Max FP4 AI Performance (TFLOPS)": ("fp4_tflops", "num", "TFLOPS", "Performance", "Peak FP4 (sparse) AI performance, Blackwell only"),
    "Max FP32 TFLOPS": ("fp32_tflops", "num", "TFLOPS", "Performance", "Peak FP32 compute, base mode"),
    "Max FP32 TFLOPS, Super mode": ("fp32_tflops_super", "num", "TFLOPS", "Performance", "Peak FP32 compute in Super mode"),
    # ---- Memory / storage ---------------------------------------------------
    "Memory": ("memory_gb", "num", "GB", "Memory", "System memory"),
    "Memory Type": ("memory_type", "text", None, "Memory", "LPDDR4 / LPDDR4x / LPDDR5 / LPDDR5X"),
    "Memory Bandwidth (GB/s)": ("mem_bandwidth_gbps", "num", "GB/s", "Memory", "Memory bandwidth, base mode"),
    "Memory Bandwidth, Super mode (GB/s)": ("mem_bandwidth_super_gbps", "num", "GB/s", "Memory", "Memory bandwidth in Super mode"),
    "Onboard Storage": ("storage_gb", "num", "GB", "Storage", "Onboard storage (eMMC/NVMe)"),
    '2.5" Drive Bays': ("drive_bays_2_5in", "num", "bays", "Storage", "2.5-inch drive bays"),
    # ---- Power --------------------------------------------------------------
    "Power Envelope": ("power_w", "range", "W", "Power", "Module power envelope, base mode"),
    "Power Envelope, Super mode": ("power_super_w", "range", "W", "Power", "Module power envelope in Super mode"),
    "Max Power Consumption": ("max_power_consumption_w", "num", "W", "Power", "Max system power draw"),
    "Power Input": ("power_input_v", "range", "V", "Power", "DC input voltage range"),
    "PoE Standard": ("poe_standard", "text", None, "Power", "802.3af / 802.3at"),
    "PoE Total Power Budget (W)": ("poe_budget_w", "num", "W", "Power", "Total PoE power available"),
    # ---- Thermal / environmental -------------------------------------------
    "Min Operating Temp (device)": ("op_temp_min_c", "num", "°C", "Thermal", "Device ambient operating temp, min"),
    "Max Operating Temp (device)": ("op_temp_max_c", "num", "°C", "Thermal", "Device ambient operating temp, max"),
    "Operating Temp Condition": ("op_temp_condition", "text", None, "Thermal", "Caveat on the operating temp range"),
    "Module Max TTP Temperature": ("module_ttp_max_c", "num", "°C", "Thermal", "Module thermal transfer plate max (NOT ambient)"),
    "Module Max Junction Temperature": ("junction_max_c", "num", "°C", "Thermal", "Silicon junction max (NOT ambient)"),
    "Cooling": ("cooling", "text", None, "Thermal", "Fanless / Fan"),
    "Humidity Rating": ("humidity_rating", "text", None, "Environmental", "Operating humidity"),
    # ---- I/O ----------------------------------------------------------------
    "Ethernet Ports": ("ethernet_ports", "num", "ports", "I/O", "Number of Ethernet ports"),
    "Max Ethernet Speed": ("max_ethernet_gbps", "gbe", "Gb/s", "I/O", "Fastest Ethernet port"),
    "SFP/QSFP Ports": ("sfp_qsfp_ports", "num", "ports", "I/O", "SFP/QSFP cages"),
    "PoE": ("has_poe", "bool", None, "I/O", "Has PoE"),
    "PoE Port Count": ("poe_ports", "num", "ports", "I/O", "Number of PoE ports"),
    "USB Ports": ("usb_ports", "num", "ports", "I/O", "Number of USB ports"),
    "HDMI": ("has_hdmi", "bool", None, "I/O", "Has HDMI output"),
    "DisplayPort": ("has_displayport", "bool", None, "I/O", "Has DisplayPort output"),
    "MIPI Camera Inputs": ("mipi_camera_inputs", "num", "inputs", "I/O", "MIPI CSI camera inputs"),
    "GMSL Camera Inputs": ("gmsl_camera_inputs", "num", "inputs", "I/O", "GMSL camera inputs (automotive cameras)"),
    "CAN Bus": ("has_can", "bool", None, "I/O", "Has CAN bus"),
    "CAN Port Count": ("can_ports", "num", "ports", "I/O", "Number of CAN ports"),
    "Serial COM": ("has_serial", "bool", None, "I/O", "Has serial COM (RS-232/422/485)"),
    "Serial Port Count": ("serial_ports", "num", "ports", "I/O", "Number of serial ports"),
    "Digital IO": ("has_dio", "bool", None, "I/O", "Has digital I/O"),
    "Digital I/O Channels (Total)": ("dio_channels", "num", "channels", "I/O", "Total digital I/O channels"),
    "Digital Input Channels": ("di_channels", "num", "channels", "I/O", "Digital input channels"),
    "Digital Output Channels": ("do_channels", "num", "channels", "I/O", "Digital output channels"),
    "M.2 Slot": ("has_m2", "bool", None, "I/O", "Has M.2 slot"),
    "M.2 Slot Count": ("m2_slots", "num", "slots", "I/O", "Number of M.2 slots"),
    "M.2 Slots (Key / Size)": ("m2_slot_keys", "list", None, "I/O", "M.2 keys and sizes"),
    "mPCIe": ("has_mpcie", "bool", None, "I/O", "Has mini-PCIe"),
    "Mini-PCIe Slot Count": ("mpcie_slots", "num", "slots", "I/O", "Number of mini-PCIe slots"),
    "PCIe Max Generation": ("pcie_max_gen", "num", "gen", "I/O", "Highest PCIe generation"),
    "SIM Slot": ("has_sim", "bool", None, "I/O", "Has SIM slot"),
    "SD/TF Card": ("has_sd_card", "bool", None, "I/O", "Has SD/TF card slot"),
    # ---- Connectivity -------------------------------------------------------
    "WiFi/Bluetooth": ("has_wifi_bt", "bool", None, "Connectivity", "Wi-Fi / Bluetooth support"),
    "Cellular": ("cellular", "text", None, "Connectivity", "4G/LTE or 5G option"),
    # ---- Mechanical / compliance -------------------------------------------
    "Form Factor": ("form_factor", "text", None, "Mechanical", "Module connector and size"),
    "Dimensions": ("dimensions_mm", "text", "mm", "Mechanical", "W × D × H"),
    "Weight": ("weight_g", "num", "g", "Mechanical", "Weight"),
    "Mounting Type": ("mounting", "list", None, "Mechanical", "Mounting options"),
    "IP Rating": ("ip_rating", "text", None, "Mechanical", "Ingress protection"),
    "Shock Rating": ("shock_rating", "text", None, "Mechanical", "Shock test spec"),
    "Vibration Rating": ("vibration_rating", "text", None, "Mechanical", "Vibration test spec"),
    "Certifications": ("certifications", "list", None, "Compliance", "Certifications / standards"),
    "Application Domains": ("application_domains", "list", None, "Application", "Target application domains"),
    # ---- Ecosystem ----------------------------------------------------------
    "Marketplace Listings": ("marketplace_listings", "text", None, "Ecosystem", "Where it is listed"),
    "Partner Programs": ("partner_programs", "text", None, "Ecosystem", "NVIDIA partner program"),
}

# Columns derived by the pipeline (not read from a single table cell).
DERIVED_COLUMNS = {
    "product_category": "Module / Developer Kit / Board Kit / Partner System: Device Type if printed, else 'Partner System' when a Manufacturer is printed",
    "manufacturer": "Taken from the table when present; for NVIDIA datasheets (no Manufacturer row) derived from the file name prefix",
}
