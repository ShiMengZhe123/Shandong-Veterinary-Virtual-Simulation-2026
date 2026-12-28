"""Procurement-aligned classroom scenarios. Signals and quantities are simulated."""
from collections import Counter
from math import isfinite

DIMENSIONS = {
    "equipment": "设备操作", "sequence": "工艺顺序", "parameter": "模拟参数判断",
    "quality": "质量控制", "gmp": "GMP 合规", "diagnosis": "故障诊断",
    "records": "过程记录", "knowledge": "专业知识掌握",
}

def step(ident, station, label, dimension="equipment", question=None, options=(), key=None,
         signal=None, source=None):
    return dict(id=ident, equipment=station, label=label, dimension=dimension,
                question=question, options=options, key=key, signal=signal, source=source)

# New operations are inserted relative to existing IDs so the animation and legacy report contracts remain stable.
INSERTS = {
 "m01": {
    "joints":[step("inspect_needle","washer","检查针头与喷淋孔"),step("inspect_return","washer","核对储水槽、溢水与溢排管")],
    "filter":[step("install_filter","washer","装入滤芯并锁止",signal="滤芯已就位")],
    "fill":[step("verify_fill","washer","回读清洗槽液位","parameter","液位达到教学标线后应如何处理？",("关闭入槽阀","继续注水","旁路报警"),"关闭入槽阀","入槽阀关闭")],
    "warmup":[step("oven_limit","tunnel","核对温控停机保护",signal="温控保护已核对")],
    "aircheck":[step("air_pressure","tunnel","检查各段模拟风压","parameter",signal="各段风压已核对")],
    "supplies":[step("air_supply","washer","开启模拟压缩空气阀"),step("wash_pressure","washer","回读注射用水及压缩空气供给状态","parameter")],
    "heating":[step("wash_pump","washer","启动水泵",signal="水泵运行")],
    "spray":[step("spray_valve","washer","开启喷淋控制阀并回读压力",signal="喷淋回路开启")],
    "ultrasonic":[step("ultrasound_check","washer","核对超声频率教学状态","parameter")],
    "sample":[step("wash_sample_result","washer","判读试洗取样","quality","样品卡：检验结果合格。选择处置。",("继续自动操作","直接放行","忽略取样记录"),"继续自动操作")],
    "autowash":[step("main_freq","washer","回读主机频率","parameter"),step("mesh_freq","washer","回读网带频率","parameter")],
    "day_mode":[step("belt_auto","tunnel","确认走带自动与日间工作状态")],
    "transfer":[step("drying_record","tunnel","记录干燥灭菌教学过程","records")],
 },
 "m02": {
    "charge_water":[step("charge_temperature","tank_concentrate","判断投料时机","parameter","条件卡：罐内状态尚未达到教学投料条件。如何处置？",("等待达标后再投料","现在投料","忽略记录"),"等待达标后再投料")],
    "stir_concentrate":[step("adsorption_choice","tank_concentrate","按教学批次卡判断吸附分支","knowledge",signal="吸附分支已核对"),step("adsorption_mix","tank_concentrate","执行模拟吸附与计时",signal="模拟吸附已完成")],
    "sample_concentrate":[step("transfer_valve","pump_filter","确认浓配过滤路线和输送阀",signal="输送阀已打开")],
    "stir_dilute":[step("ph_measure","qc_station","测量并记录模拟 pH","quality"),step("ph_decision","tank_dilute","按批次卡判断是否调节 pH","parameter"),step("ph_mix","tank_dilute","完成模拟调节并复核混匀",signal="模拟 pH 已复核"),step("make_to_volume","tank_dilute","独立定容并复核液位",signal="定容完成"),step("concentration","qc_station","计算模拟浓度","knowledge","教学样本 A 含 6 个质量单位，定容至 3 个体积单位。每体积单位含多少？",("2","3","18"),"2"),step("intermediate_qc","qc_station","登记中间产品的含量与 pH 检查","quality")],
    "filter_inspect":[step("visible_particles","qc_station","检查可见异物","quality"),step("subvisible_particles","qc_station","读取不溶性微粒教学结果","quality")],
 },
 "m03": {
    "check_gas":[step("gas_valve","seal_machine","确认模拟燃气阀状态"),step("oxygen_valve","seal_machine","确认模拟氧气阀状态"),step("flowmeter","seal_machine","核对两路模拟流量计","parameter"),step("flame_enable","seal_machine","启用虚拟火焰状态",signal="虚拟火焰已启用")],
    "inspect_trial":[step("trial_defect","qc_station","判断试封样本","quality","样品有明显球状膨起，选择缺陷名称。",("泡头","焦头","装量不足"),"泡头"),step("adjust_flame","seal_machine","执行虚拟热区校正"),step("adjust_jaw","seal_machine","调整虚拟拉丝钳",signal="拉丝钳已调整"),step("trial_release","qc_station","复查试封并确认合格","quality")],
    "inspect_product":[step("check_fill_variation","qc_station","测量模拟装量偏差","quality"),step("check_visible","qc_station","检查可见异物","quality"),step("correct_fill","filling_head","确认偏差后执行模拟装量校正",signal="装量偏差已校正"),step("reject_ampoules","qc_station","挑出焦头、泡头、封口不严和装量不足样品","quality","四件缺陷样本和一件正常样本。应隔离哪组？",("四件缺陷样本","只有焦头","所有样品均留在线上"),"四件缺陷样本","不合格样品已隔离")],
 },
 "m04": {
    "load_cart":[step("cart_into_cabinet","sterilizer_cart","沿对接轨道将安瓿载架送入柜内",signal="前侧载架转移启动")],
    "check_service":[step("cabinet_power","autoclave_controls","接通教学灭菌柜电源",signal="控制电源开启"),step("service_valves","autoclave_controls","核对公用工程阀位",signal="公用工程阀位已确认")],
    "set_cycle":[step("cycle_temperature","autoclave_controls","配置温度独立教学设定","parameter"),step("cycle_time","autoclave_controls","配置灭菌教学时长","parameter"),step("spray_time","autoclave_controls","配置喷淋教学时长","parameter")],
    "open_rear":[step("unload_cart","sterilizer_cart","将安瓿载架转移至后侧转运车",signal="后侧载架转移启动")],
    "inspect_leak":[step("broken_ampoule","inspection_table","隔离破碎样品","quality"),step("leak_reject","inspection_table","处理检漏不合格批次","quality","样品卡显示检漏未通过。应如何处置？",("隔离并记录","与合格品混放","直接放行"),"隔离并记录","检漏不合格样品已隔离")],
 },
 "m05": {
    "check_filler":[step("filler_power","oral_filler","接通虚拟灌装机电源",signal="灌装电源已开启")],
    "start_capper":[step("sample_clock","qc_station","核对教学时钟并取样","parameter",signal="首次抽检已开始")],
    "inspect_oral":[step("oral_volume","qc_station","独立检验单瓶装量","quality"),step("oral_seal","qc_station","独立检验封口","quality"),step("oral_visible","qc_station","独立检查可见异物","quality"),step("oral_reject","qc_station","隔离不合格样品","quality","抽检发现可见异物，选择处置。",("单独隔离并记录","混入合格品","只复核装量"),"单独隔离并记录","异常样品已隔离"),step("sample_second","qc_station","执行下一轮按时抽检","quality",signal="第二次抽检完成")],
 },
 "m06": {
    "power_up":[step("power_subsystems","lyophilizer_controls","核对电源与控制子系统",signal="教学电源检查通过")],
    "pre_freeze":[step("evaluate_freeze","lyophilizer_controls","判读预冻模拟轨迹","parameter","曲线卡：产品温度尚未进入预冻适用区间。请选择。",("维持当前阶段并复核","立即转换一次干燥","打开箱门"),"维持当前阶段并复核"),step("cold_trap","lyophilizer_controls","确认后箱冷阱教学状态"),step("vacuum_enable","lyophilizer_controls","开启模拟真空系统",signal="真空系统开启"),step("shelf_heat","lyophilizer_controls","确认板层供热与真空监视","parameter")],

    "primary_dry":[step("transition_curve","lyophilizer_controls","依据曲线确认转换节点","quality","曲线卡：升华信号仍明显。请选择。",("继续观察一次干燥","直接进入再干燥","直接压塞"),"继续观察一次干燥")],
    "secondary_dry":[step("oil_curve","lyophilizer_controls","读取导热油模拟趋势","parameter"),step("hold_check","lyophilizer_controls","核对恒温与保温信号","parameter")],
    "inspect_curve":[step("collapse_fault","lyophilizer_controls","分析疑似塌陷或喷瓶样本","quality","外观异常与过程曲线都存在偏差。应如何处理？",("分别记录现象和曲线证据","忽略曲线","直接接受样品"),"分别记录现象和曲线证据"),step("hydraulic_stop","shelf_stack","触发教学液压压塞",signal="液压压塞完成")],
    "finish_lyo":[step("aseptic_transfer","shelf_stack","执行教学无菌转运记录","records",signal="托盘转运完成"),step("lyo_cap","shelf_stack","确认转运后教学轧盖",signal="模拟轧盖完成")],
 },
 "m07": {
    "charge_extract":[step("extract_water","extractor","执行模拟加水并确认液位",signal="模拟加水完成")],
    "receive_extract":[step("extract_repeat_water","extractor","第二次加水"),step("extract_repeat_heat","extractor_controls","第二次模拟加热"),step("extract_repeat_filter","filter_vessel","第二次放液并过滤","sequence",signal="第二次滤液已转入暂存"),step("remove_residue","extractor","确认提取完成并排渣",signal="模拟排渣完成"),step("evaporator_prepare","evaporator","核对浓缩器、收集罐及排水路线")],
    "feed_evaporator":[step("evaporator_start","evaporator_controls","启动教学浓缩器",signal="浓缩器启动"),step("drain_condensate","evaporator_controls","执行初段模拟冷凝水排放",signal="初段冷凝水已排放")],
    "inspect_extract":[step("concentrate_transfer","holding_tank","将模拟浓缩液泵入储罐",signal="浓缩液转入储罐"),step("evaporator_stop","evaporator_controls","关闭浓缩器",signal="浓缩器停止"),step("final_condensate","evaporator_controls","确认结束排放并记录","records","结束时仍有模拟余液。选择处置。",("按教学卡完成结束排放并记录","退出不记录","直接转入下批"),"按教学卡完成结束排放并记录","结束排放完毕")],
 },
}

LESSONS = {
 "m01": ("能辨认洗瓶水路、供气、超声及干燥区，按取样结果判断能否转序。",
         "容器前处理、洗瓶流路、取样判断、干燥与热处理、清洁和避免再次污染。",
         "借助水路图，把入槽、循环、喷淋分开，解释为什么试洗要先取样。",
         "比较主机频率与网带频率异常时应查阅的两类证据。",39),
 "m02": ("区分浓配、稀配、两次过滤和定容，完成条件判断和教学浓度计算。",
         "溶解顺序、条件吸附、膜分离、质量/体积浓度、pH、可见与不溶性微粒。",
         "对照批次卡判断吸附和 pH 调节是否适用，练习用质量除以终体积。",
         "解释为何过滤结果、滤材适用性与含量或 pH 检测需分别记录。",40),
 "m03": ("从试封样本辨识灌封缺陷，能说明校正和隔离的理由。",
         "料道、虚拟火焰、拉丝机构、装量与封口质量、偏差及隔离。",
         "比较焦头与泡头样本，写下两种可观察的差异。",
         "举例说明为何封口外观结果不能代替装量和可见异物检查。",40),
 "m04": ("理解前后门联锁、模拟循环与检漏样品处置之间的关系。",
         "最终灭菌、F₀ 等效时间概念、循环记录、联锁、破损与检漏不合格隔离。",
         "解释为什么联锁用于限制操作，列出需要保留的循环证据。",
         "对照周期记录与不合格样品记录，写出两项应由教师复核的风险。",41),
 "m05": ("完成供瓶、灌装、封口和周期抽检，能识别应隔离的样品。",
         "口服液与注射剂质量控制差异、微生物质量概念、防腐剂限制、密封性与抽检。",
         "对比装量、封口和可见异物三项检查的观察对象。",
         "说明加速教学时钟如何映射到样品记录，比较首检和下一轮抽检。",41),
 "m06": ("依据课程信号区分阶段，判读异常曲线并理解压塞和转运。",
         "水的三相、升华、真空、预冻、一次干燥、再干燥、塌陷和喷瓶。",
         "在三相图中指出固相向气相的路径，并对照冷阱与板层的作用。",
         "比较异常样品外观与节点曲线，提出待教师验证的解释。",
         41),
 "m07": ("完成可重复的提取循环、排渣与单效浓缩，核对各阶段物料去向。",
         "煎煮与回流、溶剂选择、固液分离、热量与冷凝、浓缩前后物料记录。",
         "画出滤液、药渣、浓缩液和冷凝水的四条路径。",
         "比较重复提取与浓缩的操作目的，列出影响教学效率的记录项。",42),
}

FAULTS = {
 "m01": ("供气信号异常", "阀位已切换，压力读数仍未恢复。", "打开状态和实测信号是哪两类证据？",
         ("供给路径","包装台","实训账号"), "供给路径"),
 "m02": ("过滤压差异常", "模拟上游信号升高，下游通量下降。", "哪两处读数可以用于交叉比较？",
         ("过滤器与输送回路","浓配原料标签","显示主题"), "过滤器与输送回路"),
 "m03": ("试封质量异常", "模拟出料样品连续出现封口形态差异。", "样本的何处发生变化？可对照哪一段历史记录？",
         ("试封和拉丝机构","配液罐","人员登录"), "试封和拉丝机构"),
 "m04": ("柜体联锁异常", "启动指令收到，设备仍处于等待状态。", "执行下一步之前，哪些状态可以在界面上独立核对？",
         ("门位与联锁记录","取样表配色","仓库位置"), "门位与联锁记录"),
 "m05": ("灌装量异常", "连续取样显示模拟装量分布波动。", "哪些过程与样品测量能够互相验证？",
         ("供瓶、灌装与测量记录","登录记录","冻干箱门"), "供瓶、灌装与测量记录"),
 "m06": ("冻干曲线异常", "模拟压力曲线存在独立异常段。", "哪些曲线应与异常发生的时间点对齐？",
         ("真空、板层与产品曲线","外包装图","人员名单"), "真空、板层与产品曲线"),
 "m07": ("滤液回读异常", "第二次提取后暂存读数没有增加。", "对比两次循环时，哪几项记录能帮助定位？",
         ("放液阀、滤液去向与暂存","轧盖记录","工厂地图"), "放液阀、滤液去向与暂存"),
}

# Each module has a distinct, deterministic rubric. Instructors may set the independent GMP share.
BASE_WEIGHTS = {
 "m01": (13,15,13,10,25,8,8,8), "m02": (8,13,18,11,25,8,7,10),
 "m03": (14,10,10,16,25,10,7,8), "m04": (10,12,12,16,25,10,8,7),
 "m05": (12,10,12,18,25,8,8,7), "m06": (9,12,16,13,25,10,7,8),
 "m07": (12,17,10,9,25,8,11,8),
}

def rubric(module, gmp, has_fault):
    weights = dict(zip(DIMENSIONS, BASE_WEIGHTS[module]))
    if not has_fault:
        weights["sequence"] += weights.pop("diagnosis")
    remaining = [key for key in weights if key != "gmp"]
    total = sum(weights[key] for key in remaining)
    adjusted = {key: (100-gmp)*weights[key]//total for key in remaining}
    for key in sorted(remaining,key=lambda k: ((100-gmp)*weights[k])%total,reverse=True)[:100-gmp-sum(adjusted.values())]:
        adjusted[key] += 1
    return {key:gmp if key=="gmp" else adjusted[key] for key in weights}

# Stable GLB mesh identifiers, scoped by workshop. One successful event per contact.
CONTACTS = {
    "m01": {
        "joints": "washer_header_joint washer_header_joint1 washer_spray_nozzle washer_basin washer_overflow washer_discharge",
        "inspect_needle": "washer_spray_nozzle washer_spray_nozzle1 washer_spray_nozzle2 washer_spray_nozzle3 washer_spray_nozzle4 washer_spray_nozzle5 washer_spray_nozzle6",
        "inspect_return": "washer_basin washer_overflow washer_discharge",
        "filter": "washer_filter washer_filter_cap washer_filter_insert",
        "install_filter": "washer_filter_insert", "fill": "washer_fill_handle",
        "oven_limit": "controls_display", "aircheck": "tunnel_air_stack tunnel_air_stack1 tunnel_air_stack2",
        "air_pressure": "tunnel_air_flange tunnel_air_flange1 tunnel_air_flange2",
        "confirm_heat": "controls_display", "spray_valve": "washer_spray_valve",
    },
    "m02": {"prepare": "tank_lid tank_port tank_body", "filter_inspect": "filter_shell filter_core filter_shell1 filter_core1"},
    "m03": {"check_feed": "belt rail feed_guard", "check_gas": "gas_post oxygen_post",
            "gas_valve": "gas_handle", "oxygen_valve": "oxygen_handle", "adjust_jaw": "seal_jaw",
            "reject_ampoules": "ampoule_burnt_body ampoule_bulb_body ampoule_unsealed_body ampoule_underfill_body"},
    "m04": {"check_chamber": "chamber_side door_front_handle door_rear_handle cycle_indicator",
            "load_cart": "cart_tray", "cart_into_cabinet": "cart_handle_grip",
            "close_front": "door_front_handle", "open_rear": "door_rear_handle",
            "check_service": "service_riser console_screen", "unload_cart":"cart_handle_grip",
            "broken_ampoule":"broken_sample", "leak_reject":"leak_reject_sample"},
    "m05": {"check_bottles": "bottle belt rail", "check_filler": "oral_filling_head oral_filling_head1 oral_filling_head2 oral_filling_head3 filler_guard",
            "filler_power":"oral_start_button","oral_reject":"oral_reject_sample"},
    "m06": {"check_chamber":"chamber_side door_front_seal door_front_window",
            "check_shelves":"lyo_shelf lyo_shelf1 lyo_shelf2 lyo_shelf3 freeze_training_tray",
            "load_trays":"freeze_training_tray", "close_door":"door_front_handle",
            "inspect_curve":"console_screen vacuum_pump","hydraulic_stop":"freeze_press_impactor",
            "aseptic_transfer":"freeze_sample_transfer"},
    "m07": {"check_extract":"tank_body tank_port sight_tube", "evaporator_prepare":"tank_lid evaporator_separator pipe valve_body",
            "drain_condensate":"extract_condensate_valve","concentrate_transfer":"extract_holding_tank"},
}

# Student decisions use virtual labels only. The lesson contains no production formula.
BATCH_CHECKS={
    "add_material":("工单指定示教物料 A，选择要登记的容器。",("待核定容器","示教物料 A","示教物料 B"),"示教物料 A"),
    "visible_particles":("样品观察卡显示可见异物，如何登记？",("记录异常并隔离","标为正常"),"记录异常并隔离"),
    "subvisible_particles":("模拟检查单缺少微粒结果，应如何处理？",("按合格归档","补齐结果再判定"),"补齐结果再判定"),
    "check_fill_variation":("抽检卡显示装量偏离教学标线。",("登记偏差并复核","忽略标线"),"登记偏差并复核"),
    "oral_seal":("样件卡显示封口偏斜，选择记录。",("封口正常","封口异常"),"封口异常"),
    "inspect_extract":("终点观察卡缺读数，能否直接归档？",("补充观察记录","直接归档"),"补充观察记录"),
}

ADDITIONAL_CONTACTS={
    "m01":{"transfer":"conveyor_slat ampoule_body"},
    "m02":{"add_material":"tank_port","stir_concentrate":"agitator_motor","transfer_valve":"valve_grip",
           "pump_transfer":"pump","sample_concentrate":"sample","visible_particles":"sample_lamp"},
    "m03":{"inspect_product":"ampoule_normal_body ampoule_normal_tip","trial_defect":"ampoule_bulb_tip"},
    "m04":{"cabinet_power":"console_key","service_valves":"service_branch_collar service_branch_collar1 service_branch_collar2",
           "inspect_leak":"sample_lamp sample"},
    "m05":{"transfer_capper":"capper_rotary_table","start_capper":"capper_head","oral_volume":"oral_passing_sample"},
    "m06":{"power_up":"console_key","vacuum_enable":"vacuum_pump","finish_lyo":"freeze_training_tray"},
    "m07":{"mix_extract":"agitator_motor","filter_extract":"valve_grip extract_filter_core",
           "extract_repeat_filter":"valve_grip extract_filter_core","feed_evaporator":"tank_port",
           "final_condensate":"extract_condensate_valve"},
}

def curriculum(module, legacy, settings):
    first,last=legacy[0]["equipment"],legacy[-1]["equipment"]
    result = [step("gmp_gown",first,"核对人员更衣与作业资格","gmp","模拟更衣卡显示资格登记缺失。请选择。",("补核资格后再入区","直接入区","只记录设备状态"),"补核资格后再入区"),
              step("gmp_clearance",first,"确认清场与设备清洁记录","gmp","工位残留上一批标签。请选择。",("先隔离并完成清场","开始本批操作","只擦拭界面"),"先隔离并完成清场"),
              step("gmp_preflight",first,"执行生产前双项核对","gmp")]
    for item in legacy:
        extra = INSERTS[module].get(item["id"], ())
        extra = [step for step in extra if (step["id"]!="adsorption_mix" or settings["adsorption"])
                 and (step["id"]!="ph_mix" or settings["ph"])]
        dimension = "parameter" if item["profile"] else "sequence"
        if item["id"].startswith(("inspect_","sample_")): dimension = "quality"
        if item["id"] in ("confirm_heat","inspect_trial","inspect_leak","inspect_oral","inspect_curve","inspect_extract"):
            dimension="knowledge"
        if item["id"]==legacy[-1]["id"] and module in ("m01","m07"): dimension="records"
        result.append({**item,"dimension":dimension})
        for addition in extra:
            ident = addition["id"]
            selected = addition
            if ident in ("adsorption_choice","ph_decision"):
                field = "adsorption" if ident=="adsorption_choice" else "ph"
                selected = {**addition,
                            "question":"本轮教学批次卡：" + ("要求执行本项。" if settings[field] else "本项不适用。"),
                            "options":("执行","本批不适用"),"key":"执行" if settings[field] else "本批不适用"}
            result.append({**selected,"phase":item["phase"],"profile":None})
    result.extend([
        {**step("gmp_quality",last,"登记质量检查和异常处置","gmp","发现模拟偏差时，哪项记录可追溯？",("记录批次、观察与处置","只记录完成","删除偏差记录"),"记录批次、观察与处置"),"phase":3,"profile":None},
        {**step("gmp_finish",last,"完成清场与生产记录归档","gmp"),"phase":3,"profile":None},
    ])
    for item in result:
        ident=item["id"]
        item["interaction"]=interaction(item)
        item["part"]=PARTS.get(ident)
        if settings.get("controlVersion",0)>=3:
            contacts=CONTACTS[module].get(ident,"").split()
            if settings["controlVersion"]>=4:
                contacts=ADDITIONAL_CONTACTS[module].get(ident,"").split() or contacts
                if ident in BATCH_CHECKS:
                    question,options,answer=BATCH_CHECKS[ident]
                    item.update(question=question,options=options,key=answer)
            if module=="m03" and settings["controlVersion"]>=5:
                contacts={
                    "flowmeter":["seal_flow_gauge","oxygen_flow_gauge"],
                    "flame_enable":["seal_burner"],
                    "adjust_flame":["seal_adjust_ring"],
                }.get(ident,contacts)
            if contacts:
                item.update(contacts=contacts,part=contacts[0],contactCount=len(contacts))
        if ident in PARAMETERS and settings.get("controlVersion",0)>=2:
            title,unit,target,tolerance,minimum,maximum=PARAMETERS[ident]
            target=settings.get("targets",{}).get(ident,target)
            item.update(profile=None,question=None,options=(),key=None,dimension="parameter",
                        parameter={"label":title,"unit":unit,"target":target,"tolerance":tolerance,
                                   "min":minimum,"max":maximum,"source":"项目虚拟设备工单 · 未经药学审校"})
        elif ident in ("cycle_temperature","cycle_time","spray_time","main_freq","mesh_freq"):
            label=item["label"]
            item.update(question=label+"。旧版工单标记为 B。",options=("A","B","C"),key="B",signal=label+"已核对")
        item.setdefault("phase",0)
        item.setdefault("profile",None)
    return result

# Classroom emulator values. The rubric does not use manufacturing setpoints.
PARAMETERS = {
 "warmup":("烘箱升温指令","%",58,2,0,100), "supplies":("供给教学差压","kPa",14,1,0,40),
 "heating":("洗瓶加热指数","%",42,2,0,100), "spray":("喷淋教学压差","kPa",9,1,0,30),
 "ultrasonic":("超声驱动指令","%",31,2,0,100), "autowash":("洗瓶速度指令","%",46,2,0,100),
 "main_freq":("主机电机指令","Hz",18,1,0,40), "mesh_freq":("网带电机指令","Hz",9,1,0,25),
 "charge_water":("浓配起始液位","%",24,2,0,100), "add_dilution":("稀配加水液位","%",62,2,0,100),
 "make_to_volume":("定容模拟刻线","%",80,1,0,100), "set_speed":("进料速度指令","%",36,2,0,100),
 "set_fill":("灌装校准比例","%",52,2,0,100), "set_cycle":("灭菌柜控制器功率","%",48,2,0,100),
 "cycle_temperature":("虚拟温控指数","%",66,2,0,100), "cycle_time":("灭菌动画时长","仿真秒",6,0,3,15),
 "spray_time":("喷淋动画时长","仿真秒",2,0,1,5), "set_volume":("灌装活塞模拟行程","%",54,2,0,100),
 "pre_freeze":("预冻冷却指数","%",34,2,0,100), "primary_dry":("一次干燥真空指数","%",57,2,0,100),
 "secondary_dry":("再干燥供热指数","%",62,2,0,100), "charge_extract":("提取投料教学液位","%",35,2,0,100),
 "concentrate":("浓缩模拟功率","%",51,2,0,100),
}

INTERACTIONS = {
 "knowledge":"知识判断","inspection":"设备检查","mechanical":"机械操作","parameter":"模拟参数",
 "material":"物料操作","quality":"质量检查","gmp":"GMP 合规","record":"生产记录",
}
PARTS = {
 "joints":"washer_header_joint","inspect_needle":"washer_spray_nozzle","inspect_return":"washer_basin",
 "prepare":"tank_lid","evaporator_prepare":"tank_lid","filter":"washer_filter_insert","install_filter":"washer_filter_insert","spray_valve":"washer_spray_valve",
 "transfer_valve":"solution_filter_cartridge","make_to_volume":"solution_sample_gauge",
 "reject_ampoules":"ampoule_normal_body","trial_defect":"ampoule_bulb_tip",
 "cart_into_cabinet":"rack_tray","unload_cart":"rack_tray",
 "leak_reject":"leak_reject_sample","oral_volume":"oral_passing_sample","oral_reject":"oral_reject_sample",
 "hydraulic_stop":"freeze_press_impactor","aseptic_transfer":"freeze_sample_transfer",
 "drain_condensate":"extract_condensate_valve","final_condensate":"extract_condensate_valve",
 "concentrate_transfer":"extract_holding_tank",
}
MATERIAL = frozenset("""
 transfer add_material adsorption_mix pump_transfer receive_dilute ph_mix cart_into_cabinet
 load_cart unload_cart transfer_capper load_trays aseptic_transfer finish_lyo charge_extract
 extract_water drain_extract filter_extract receive_extract feed_evaporator extract_repeat_water
 extract_repeat_filter remove_residue concentrate_transfer
""".split())

def interaction(item):
    ident=item["id"]
    if ident in PARAMETERS:
        return "parameter"
    if item["dimension"]=="gmp":
        return "gmp"
    if ident in MATERIAL:
        return "material"
    if item["dimension"]=="records":
        return "record"
    if item["dimension"]=="quality" or ident in ("inspect_trial","inspect_leak","inspect_oral","inspect_extract"):
        return "quality"
    if item.get("question"):
        return "knowledge"
    if ident.startswith(("check","inspect","verify","confirm","read")) or ident in ("joints","filter","aircheck","air_pressure","oven_limit","prepare","evaporator_prepare"):
        return "inspection"
    return "mechanical"


def reading_matches(spec,value):
    return (type(value) in (int,float) and spec["min"]<=value<=spec["max"] and isfinite(value)
            and abs(value-spec["target"])<=spec["tolerance"])


def score(module, settings, plan, events, completed):
    weights = rubric(module,settings["gmp"],settings["fault"])
    failures = Counter()
    detail = []
    for item in events:
        if item.get("ok"):
            continue
        dimension = item.get("dimension","sequence")
        if dimension not in weights:
            continue
        failures[dimension] += 1
        detail.append({"dimension":DIMENSIONS[dimension],"step":item.get("label") or item["step"],
                       "reason":item.get("error"),"reinforcement":SUGGESTIONS[dimension]})
    incomplete=[]
    if settings.get("controlVersion",0)>=3:
        incomplete=[item["label"] for item in plan if item["id"] not in completed]
        for item in plan:
            if item["id"] not in completed:
                failures[item["dimension"]]+=1
        if settings["fault"] and not any(e["step"]=="diagnosis_judge" and e["ok"] for e in events):
            incomplete.append("模拟故障诊断")
            failures["diagnosis"]+=1
    correct = Counter(item["dimension"] for item in plan)
    if settings["fault"]:correct["diagnosis"]=1
    dimensions=[]
    for dimension, weight in weights.items():
        capacity=max(1,correct[dimension])
        lost=min(weight,(weight*failures[dimension]+capacity-1)//capacity)
        dimensions.append({"id":dimension,"label":DIMENSIONS[dimension],"weight":weight,"earned":weight-lost,
                           "lost":lost,"errors":failures[dimension],"reinforcement":SUGGESTIONS[dimension]})
    earned=sum(row["earned"] for row in dimensions)
    if incomplete:
        required=len(plan)+int(settings["fault"])
        earned=min(earned,100*(required-len(incomplete))//required)
    cost=sum(event.get("cost",0) for event in events)
    return {"score":max(0,earned-cost),"dimensions":dimensions,"incomplete":incomplete,
            "completionPenalty":sum(row["earned"] for row in dimensions)-earned,"hintCost":cost,
            "losses":detail,"policy":"课堂模拟评价，正式评价标准待专业审校"}

SUGGESTIONS = {
 "equipment":"复习设备与控制部件的对应关系，再从该工位重做。",
 "sequence":"把上游条件、当前操作、下游确认分开复习。",
 "parameter":"对照教学批次卡解释每项信号的含义。",
 "quality":"对样品现象、风险和隔离记录逐项复核。",
 "gmp":"复核更衣、清洁、清场、生产及偏差记录。",
 "diagnosis":"练习先观察信号，再形成判断并列出核验证据。",
 "records":"比较示例报告中时间、批次和结论的关联。",
 "knowledge":"回到模块知识点，解释判断依据并重做例题。",
}

DEFAULT = {"gmp":25,"adsorption":True,"ph":True,"fault":False,"hints":False,"controlVersion":5}

def public_plan(plan, blind=False):
    hidden={"key","contacts","part"} if blind else {"key"}
    return [{key:value for key,value in item.items() if key not in hidden} for item in plan]
