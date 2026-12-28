"""Design geometry for the existing package-3 device IDs.

Dimensions are provisional furniture and equipment envelopes in Maya centimeters.
Motion describes component recognition only and does not encode clinical procedures.
"""
from functools import partial
from math import cos, sin, tau


def shell(m, name, part, size, pos, material="enamel", radius=1, **kw):
    return m.block(name, part, size, pos, material, radius, **kw)


def face(m, name, width, height, x, y, z):
    shell(m,name+"_case","显示器外壳",(width,height,3.1),(x,y,z),"grip",1)
    shell(m,name+"_glass","显示区域",(width*.89,height*.80,.62),(x,y+.19,z+1.65),"display",.24)
    for n in range(3):
        m.tube(name+"_indicator"+str(n),"状态指示",.26,.35,(x+width*(.28-n*.066),y-height*.44,z+1.9),
               "accent",(90,0,0))


def wheeled_base(m, width, length):
    shell(m,"base","底盘",(width,5,length),(0,8,0),"steel",2)
    for i,(x,z) in enumerate(((-width*.38,-length*.39),(width*.38,-length*.39),
                              (-width*.38,length*.39),(width*.38,length*.39))):
        m.tube("castor_"+str(i),"脚轮",3.4,2.9,(x,3.5,z),"grip",(0,0,90))
        shell(m,"castor_mount_"+str(i),"脚轮支座",(4,4,4),(x,6,z),"steel",.65)


def fitted_door(m, w,h,d,x,y,z,index=0,opening=True):
    sign=-1 if x<0 else 1
    prefix="door_"+str(index)
    hinge=(x+sign*w*.49,y,z)
    move=("y", sign*47,hinge) if opening else None
    shell(m,prefix,"柜门",(w,h,d),(x,y,z),"enamel",.65,slide=move)
    shell(m,prefix+"_pull","拉手",(1.8,h*.27,2.9),(x-sign*w*.32,y,z+2.1),"steel",.50,slide=move)
    for j in (-1,1):
        m.tube(prefix+"_hinge_"+str(j).replace("-","m"),"铰链",.72,5,(hinge[0],y+j*h*.31,z-.7),"steel")


def carcass(m, w,h,d,material="enamel",doors=True):
    for side,sign in (("left",-1),("right",1)):
        shell(m,side,"侧板",(2.5,h-5,d),(sign*(w/2-1.25),(h+2)/2,0),material,1)
    for name,y in (("shelf",h*.50),("floor",5),("top",h-1.7)):
        shell(m,name,"搁板",(w,3,d),(0,y,0),"steel" if name=="top" else material,1)
    shell(m,"back","背板",(w-3,h-5,1.6),(0,h*.50,-d/2+.8),material,.60)
    shell(m,"kick","踢脚",(w-5,4,d-6),(0,2,0),"grip",1.1)
    if doors:
        for idx,sign in enumerate((-1,1)):
            fitted_door(m,w*.474,h-10,2.3,sign*w*.245,(h+3)/2,d/2,idx)


def workstation(m, stem, kind):
    if kind=="reception":
        shell(m,"plinth","踢脚",(154,10,58),(0,5,0),"grip",3)
        shell(m,"shell","前台台体",(163,76,60),(0,48,0),"wood",5)
        # Continuous rounded counter and accent fascia over the cabinet body.
        shell(m,"top","接待台面",(175,6,76),(0,92,0),"white",2.7)
        shell(m,"fascia","前饰板",(159,35,3),(0,65,-30),"accent",1.3)
        shell(m,"visitor_ledge","访客台沿",(166,5,19),(0,104,-26),"white",2)
        for i in range(14):
            shell(m,f"flute_{i}","木纹装饰条",(1.3,30,1.9),(-71+i*10.9,65,-33),"wood",.54)
    else:
        w=156 if kind=="nursing" else 132
        carcass(m,w,91,65,"accent" if kind=="nursing" else "enamel")
        shell(m,"worktop","护理台面" if kind=="nursing" else "配药台面",(w+5,4.3,71),(0,93,0),"white",1.8)
        shell(m,"splashback","挡水板",(w,9,2.2),(0,98,-32),"steel",.75)
        if kind=="nursing":
            face(m,"monitor",32,22,37,111,-8)
            shell(m,"record_board","记录板",(23,1.4,27),(-44,96,6),"wood",.48)
            shell(m,"paper","记录板",(19,.45,22),(-44,97,6),"white",.16)
        else:
            shell(m,"tray","配药托盘",(37,1.8,29),(20,96,5),"steel",.65)
    m.export(stem)


def computer(m,stem):
    face(m,"monitor",42,25,0,28,-2)
    shell(m,"stand","屏幕支架",(5.4,18,6.4),(0,13,-4.7),"steel",1.8)
    shell(m,"foot","底座",(21,2,17),(0,1,-4.7),"grip",.83)
    shell(m,"keyboard","键盘",(30,1.8,9),(0,1,9.2),"grip",.67)
    for row in range(3):
        for col in range(12):
            shell(m,f"key_{row}_{col}","键帽",(1.64,.47,1.75),(-12.1+col*2.18,2.07,6.6+row*2.28),"enamel",.17)
    m.oval("mouse","鼠标",(3.1,1.57,4.3),(20,1.26,9),"grip")
    m.tube("scroll","滚轮",.55,.69,(20,2.65,10.1),"steel",(0,0,90))
    m.export(stem)


def printer(m,stem):
    shell(m,"body","打印机机身",(36,14,29),(0,7,0),"enamel",2)
    shell(m,"lid","进纸盖",(34,3,28),(0,15,-.5),"grip",1.0)
    shell(m,"bezel","操作面板",(11,3.3,6),(9,15.4,9),"steel",1)
    shell(m,"lcd","显示区域",(7.1,1,3.5),(9,17,9),"display",.29)
    shell(m,"slot","出纸口",(28,3,1.1),(0,8,14.55),"grip",.36)
    shell(m,"tray","出纸托盘",(26,1,14),(0,5,15),"steel",.32,slide=("z",.10))
    for i in range(5):
        shell(m,"vent_"+str(i),"散热槽",(6,.65,.6),(-9+i*4,10,-14.7),"grip",.20)
    m.export(stem)


def signs(m,stem,queue):
    if queue:
        face(m,"queue",67,26,0,15,0)
        for i in range(3):
            shell(m,"segment_"+str(i),"叫号显示区",(12,.65,.4),(-14+i*13,15,2.03),"amber",.13)
    else:
        shell(m,"frame","导视框",(89,24,2.7),(0,3,0),"steel",1.0)
        shell(m,"face","导视面板",(85,20,.8),(0,3,1.8),"accent",.35)
        shell(m,"marker","方向标识",(11,1.6,.4),(-28,3,2.36),"white",.2)
        shell(m,"arrow_up","方向标识",(6,1.4,.4),(-24,4.7,2.36),"white",.2,rotation=(0,0,-38))
        shell(m,"arrow_down","方向标识",(6,1.4,.4),(-24,1.3,2.36),"white",.2,rotation=(0,0,38))
    m.export(stem)


def front_aid(m,stem):
    shell(m,"box","急救箱箱体",(32,24,15),(0,12,0),"white",2.1)
    shell(m,"lid","箱门",(29,21,2.3),(0,12,7.94),"enamel",1)
    m.sweep("handle","提手",[(-7,23,0),(-6,28,0),(6,28,0),(7,23,0)],.9,"grip")
    for tag,size in (("vertical",(2.2,10,.44)),("horizontal",(10,2.2,.44))):
        shell(m,tag,"急救标识",size,(0,12,9.28),"red",.17)
    m.export(stem)


def bowl(m,stem):
    m.tube("grip","防滑底",13.9,1.55,(0,1,0),"grip")
    for i,r in enumerate((11.3,11.8,12.4,13.0,13.6)):
        m.ring("spun_band_"+str(i),"不锈钢碗壁",r,.79,(0,1.8+i*1.3,0),"steel")
    m.tube("reservoir","碗底",11.4,1.5,(0,2.98,0),"steel")
    m.tube("water","盛水区",12.25,.55,(0,4.5,0),"glass")
    m.export(stem)


def disposal(m,stem,medical):
    color="amber" if medical else "blue"
    m.tube("body","桶身",14,35,(0,18,0),color)
    m.ring("base_gasket","底圈",13.25,1,(0,1.8,0),"grip")
    m.ring("rim","桶口",14.2,1.0,(0,35.5,0),"grip")
    motion=("x",-52,(0,36,-13))
    m.tube("lid","桶盖",14.6,2.1,(0,37,0),color,slide=motion)
    m.tube("hinge","合页",1.2,9,(0,36,-13),"steel",(0,0,90))
    shell(m,"pedal","脚踏板",(9,1.5,7),(0,1.8,14),"steel",.65)
    shell(m,"label","分类标签",(9,8,.7),(0,23,14),"white",.30)
    m.export(stem)


def consumable(m,stem,cleaning):
    if cleaning:
        m.oval("bottle","喷雾瓶体",(5.0,8.4,4.5),(0,8,0),"glass")
        m.tube("collar","瓶颈",2.1,3.4,(0,16,0),"steel")
        shell(m,"trigger_head","喷头",(6.9,3.9,7.2),(0,19.3,.9),"grip",.94)
        m.sweep("trigger","扳机",[(0,18,3),(0,16.4,4.6),(0,15.4,5.6)],.62,"accent")
        shell(m,"wipes","湿巾盒",(12.1,4.9,8.4),(12,2.5,0),"white",1.4)
        shell(m,"wipe_hatch","取用口",(6.7,1.0,4.7),(12,5.4,0),"accent",.4)
    else:
        m.tube("roll","袋卷",3.9,8,(0,4.1,0),"accent",(0,0,90))
        m.ring("core_left","卷芯",1.18,.31,(-4.05,4.1,0),"grip",(0,0,90))
        m.ring("core_right","卷芯",1.18,.31,(4.05,4.1,0),"grip",(0,0,90))
        shell(m,"pull_tab","抽取片",(7.8,.30,4.9),(0,.36,5.8),"blue",.08)
    m.export(stem)


def support_table(m,stem,kind):
    if kind=="exam":
        w,h,d,finish=(65,83,165,"pad")
    elif kind=="grooming":
        w,h,d,finish=(67,81,102,"accent")
    else:
        w,h,d,finish=(73,78,171,"pad")
    wheeled_base(m,w*.71,d*.62)
    shell(m,"column","支撑底座",(w*.40,h-22,d*.27),(0,h*.46,0),"steel",3)
    movement=("y",.09)
    shell(m,"deck_frame","台架",(w,5.5,d),(0,h-5,0),"steel",2,slide=movement)
    shell(m,"deck","台面与底座" if kind=="exam" else "台面",(w-2,5,d-2),(0,h,0),finish,2,slide=movement)
    for i,sign in enumerate((-1,1)):
        m.tube("handle_"+str(i),"台缘支撑",1.5,d*.79,(sign*w*.49,h-4,0),"steel",(90,0,0),slide=movement)
    if kind=="grooming":
        m.sweep("grooming_arm","美容支架",[(-30,h,-34),(-30,h+70,-34),(-28,h+76,-34),(9,h+76,-34)],
                1.68,"steel")
    if kind=="massage":
        m.oval("headrest","头枕",(15,3.5,11),(0,h+4,-57),"accent",slide=movement)
    m.export(stem)


def clinic_tool(m,stem,kind):
    if kind=="opener":
        axis=(0,3,0)
        for i,sign in enumerate((-1,1)):
            moving=("y",sign*20,axis)
            m.ring("finger_"+str(i),"指环",2.17,.45,(sign*2.7,2.8,6.5),"steel",slide=moving)
            m.sweep("lever_"+str(i),"撑杆",[(sign*2.5,2.8,4.8),(sign*.54,3,0),
                    (sign*1.42,3,-5.4),(sign*2.6,3,-7)],.46,"steel",moving)
            m.oval("end_"+str(i),"接触端",(1.04,.53,1.8),(sign*2.62,3,-7.2),"steel",slide=moving)
        m.tube("hinge","连接轴",1.02,1.5,axis,"steel")
    elif kind=="stethoscope":
        m.sweep("flex","导音软管",[(-8,2,-6),(-4,1.55,2),(.4,1.5,7),(6.5,1.58,7.8),(9,2,2)],.56,"grip")
        for i,sign in enumerate((-1,1)):
            m.sweep("ear_"+str(i),"耳管",[(-8,2,-6),(-9+sign*1.1,2.4,-9),(-8+sign*3,3,-12)],.36,"steel")
            m.oval("tip_"+str(i),"耳塞",(.59,.53,.74),(-8+sign*3,3,-12),"enamel")
        m.tube("diaphragm","听诊头",2.45,1.1,(9,1.32,2),"steel")
        m.ring("rim","听诊头",2.2,.31,(9,1.97,2),"grip")
    else:
        shell(m,"body","手柄",(2.8,1.6,11),(0,.91,1),"white",.67)
        m.sweep("probe","探头",[(0,.84,-4),(0,.78,-6.6),(0,.71,-8)],.41,"steel")
        shell(m,"readout","显示区域",(1.25,.26,3.55),(0,1.7,.9),"display",.12)
        m.tube("switch","电源按键",.38,.26,(0,1.76,3.76),"accent",slide=("y",-.003))
    m.export(stem)


def acupuncture(m,stem):
    shell(m,"tray","针具托盘",(29,2.6,20),(0,1.4,0),"steel",1)
    shell(m,"liner","托盘内衬",(26,.7,17),(0,2.7,0),"white",.31)
    for i in range(8):
        x=-10.5+3*i
        m.tube("needle_"+str(i),"针具",.12,11,(x,3.1,-1),"steel",(90,0,0))
        m.tube("grip_"+str(i),"针柄",.35,3.3,(x,3.15,5.6),"grip",(90,0,0))
    m.export(stem)


def anesthesia(m,stem):
    wheeled_base(m,57,53)
    shell(m,"column","机身",(49,68,42),(0,46,0),"enamel",4)
    shell(m,"shelf","托架",(58,3,52),(0,81,0),"steel",1.3)
    face(m,"dashboard",39,23,0,105,4)
    for i in range(5):
        m.tube("control_"+str(i),"控制旋钮",1.6,1.7,(-14+i*7,88,20),"grip",(90,0,0))
    for i,x in enumerate((-24,24)):
        m.tube("tank_"+str(i),"气瓶筒",6.2,37,(x,41,-19),"accent")
        m.oval("tank_top_"+str(i),"气瓶肩",(6.15,4.8,6.15),(x,60,-19),"accent")
        m.tube("valve_"+str(i),"气瓶接口",1.72,5.3,(x,65,-19),"steel")
        m.sweep("hose_"+str(i),"管线",[(x,65,-18),(x,76,-11),(x*.85,76,16),(x*.70,84,20)],1.15,"grip")
    m.tube("reservoir","透明容器",4.8,15,(19,68,19),"glass")
    m.export(stem)


def pharmacy_shelf(m,stem):
    carcass(m,100,177,43,"enamel",False)
    shell(m,"high_shelf","搁板",(100,3,43),(0,136,0),"enamel",1.05)
    shell(m,"low_shelf","搁板",(100,3,43),(0,48,0),"enamel",1.05)
    for i in range(12):
        x=-34+(i%4)*23
        y=(48,88.5,136)[i//4]+7
        m.tube("bottle_"+str(i),"储药容器",3.55,10,(x,y,-1),"glass" if i%2 else "enamel")
        m.tube("cap_"+str(i),"储药瓶盖",3.74,1.55,(x,y+5.65,-1),"accent")
    fitted_door(m,47,39,2,-24,25,21.7)
    fitted_door(m,47,39,2,24,25,21.7,1)
    m.export(stem)


def analyzer(m,stem,w,h,d,kind):
    color="accent" if kind=="urine" else "enamel"
    shell(m,"base","底座",(w*.97,3,d*.96),(0,1.55,0),"grip",1.1)
    shell(m,"enclosure","分析仪外壳",(w,h-4,d),(0,h*.49,0),color,3.7)
    shell(m,"hood","罩盖",(w*.95,4,d*.91),(0,h-1,0),"enamel",1.5)
    face(m,"console",w*.52,h*.32,-w*.08,h*.67,d/2-.24)
    shell(m,"slot","样本入口",(w*.54,h*.19,1.65),(w*.08,h*.24,d/2),"grip",.72)
    shell(m,"tray","样本托盘",(w*.41,2.0,d*.34),(w*.08,h*.20,d*.46),"steel",.76,slide=("z",.12))
    for i in range(5):
        shell(m,"vent_"+str(i),"通风槽",(w*.36,.83,1),(0,4+i*2.3,-d/2-.1),"grip",.27)
    if kind=="count":
        m.tube("sample_pot","采样容器",2.75,5.4,(w*.25,3.3,d*.52),"glass")
    m.export(stem)


def imaging(m,stem,kind):
    if kind=="DR":
        shell(m,"base","机架脚座",(63,8,61),(-37,4,0),"steel",3)
        shell(m,"mast","立柱",(24,197,27),(-37,103,0),"enamel",4.5)
        shell(m,"arm","悬臂",(79,11,13),(1,174,0),"steel",3)
        shell(m,"head","球管外壳",(35,22,33),(34,161,0),"white",4)
        m.tube("collimator","限束器",11,7,(34,147,0),"grip")
        shell(m,"table_base","检查台底座",(55,30,111),(0,15,0),"steel",3)
        shell(m,"table","承托台面",(63,5,130),(0,67,0),"pad",1.9)
        shell(m,"detector","探测器托板",(38,3.1,40),(26,82,0),"grip",1.08,slide=("z",.13))
    else:
        r,depth=(89,63) if kind=="CT" else (99,118)
        center=r+20
        shell(m,"plinth","底座",(r*1.67,17,depth+15),(0,8.5,0),"steel",4.8)
        outer=m.ring("gantry","扫描孔机架",r*.73,r*.255,(0,center,0),"white",(90,0,0))
        # Scale in the torus's local Y before applying its 90° orientation.
        from maya import cmds
        cmds.setAttr(outer+".scaleY",depth/(r*.51))
        m.ring("entrance","孔口内缘",r*.495,2.7,(0,center,depth/2),"accent",(90,0,0))
        if kind=="MRI":
            m.ring("inner_trim","孔口内缘",r*.495,2.7,(0,center,-depth/2),"steel",(90,0,0))
        shell(m,"bed_base","检查床底座",(54,31,139),(0,15.5,103),"grip",5)
        shell(m,"slide","床体滑轨",(38,16,156),(0,center-18,98),"steel",3.5)
        shell(m,"bed","检查床板",(55,8,165),(0,center-8,102),"pad",2.9,slide=("z",-.30))
        face(m,"panel",21,13,r*.63,center+8,depth*.47)
    m.export(stem)


def endoscope(m,stem):
    wheeled_base(m,49,53)
    carcass(m,43,91,43,"accent")
    face(m,"monitor",34,23,0,112,2)
    m.sweep("scope","镜体软管",[(-5,97,13),(-22,82,28),(-24,43,32),(-4,38,36),
                              (17,45,31),(21,71,28)],1.12,"grip")
    shell(m,"grip","镜体手柄",(4.7,12.6,5),(21,76,28),"grip",1.55)
    m.tube("angle_key","控制旋钮",1.16,1.65,(21,80,31),"accent",(90,0,0))
    m.export(stem)


def groom_tool(m,stem,kind):
    if kind=="clipper":
        shell(m,"body","手柄",(4.9,3.1,15),(0,1.7,1.2),"grip",1.20)
        shell(m,"shield","机壳护板",(4.6,1,10),(0,3.05,2.6),"accent",.46)
        shell(m,"head","刀头",(5.2,1.45,2.7),(0,1.73,-6.7),"steel",.56)
        for i in range(12):
            shell(m,"tooth_"+str(i),"刀齿",(.23,.43,1.2),(-2.36+i*.43,1.29,-8.2),"steel",.10)
        m.tube("switch","电源键",.62,.41,(0,3.75,1),"accent",slide=("y",-.004))
    else:
        for i,sign in enumerate((-1,1)):
            m.ring("finger_"+str(i),"剪刀指环",1.62,.36,(sign*2.05-3,1.10,6.9),"grip")
            shell(m,"blade_"+str(i),"剪刃",(1.25,.32,13.2),(sign*.96-3,1.10,-.25),"steel",.14,
                  rotation=(0,sign*12,0),slide=("y",sign*22,(-3,1.1,2.5)))
        m.tube("pin","剪刀连接轴",.49,.55,(-3,1.30,2.7),"steel")
        shell(m,"comb","梳背",(1.75,.68,15),(3.92,.54,0),"accent",.31)
        for i in range(15):
            shell(m,"comb_tooth_"+str(i),"梳齿",(2.9,.33,.23),(5.8,.54,-6.6+i*.92),"steel",.10)
    m.export(stem)


def housekeeping(m,stem,kind):
    if kind=="wash":
        carcass(m,94,77,62,"enamel")
        shell(m,"basin","洗护槽底",(97,5.1,65),(0,78,0),"steel",2.4)
        for i,sign in enumerate((-1,1)):
            shell(m,"rim_"+str(i),"槽侧板",(4.5,21,63),(sign*45,89,0),"steel",1.85)
        shell(m,"back","背挡板",(95,32,4.3),(0,94,-29),"steel",1.8)
        m.sweep("tap","水嘴",[(23,105,-25),(23,123,-25),(23,129,-18),(23,130,-6),(23,123,-2)],1.55,"steel")
        m.tube("knob","水阀",3.2,2.9,(35,109,-25),"accent",slide=("y",46,(35,109,-25)))
    else:
        w,h,d=(74,81,65) if kind=="dryer" else (51,82,52)
        carcass(m,w,h,d,"accent" if kind=="dryer" else "enamel",False)
        pivot=(-w*.43,h*.47,d/2)
        motion=("y",-55,pivot)
        shell(m,"door","门框",(w*.88,h*.61,4),(0,h*.47,d/2),"grip",1.45,slide=motion)
        shell(m,"window","观察窗",(w*.76,h*.45,1.3),(0,h*.49,d/2+2),"glass",.61,slide=motion)
        shell(m,"pull","门把手",(3.1,h*.29,3.6),(w*.36,h*.48,d/2+3.1),"steel",1.35,slide=motion)
        face(m,"controls",w*.56,9,0,h-9,d/2+.45)
        for i in range(6):
            shell(m,"vent_"+str(i),"散热槽",(w*.49,.83,.7),(0,10+i*2.4,-d/2-.2),"grip",.31)
    m.export(stem)


def room_kits(m,stem):
    # The source consists of independent components placed by the existing scene.
    shell(m,"door_casing","室内门套",(178,11,20),(0,0,0),"wood",3)
    shell(m,"ceiling_light","嵌入式灯具",(210,5,49),(360,0,0),"white",2.3)
    shell(m,"skirting","走廊护墙板",(215,47,2.2),(720,0,0),"accent",.91)
    shell(m,"canopy_rim","室外雨棚饰面",(318,14,7),(1080,0,0),"enamel",2.3)
    shell(m,"bay_glazing_frame","窗楣饰面",(175,9,6),(1440,0,0),"steel",1.35)
    m.export(stem)


ASSET_RECIPES={
 "A01":("front-reception",workstation,"reception"),"A02":("front-computer",computer),
 "A03":("front-printer",printer),"A04":("front-queue-display",signs,True),
 "A05":("front-wayfinding",signs,False),"A07":("front-first-aid",front_aid),
 "A08":("front-water-bowl",bowl),"A09":("front-bag-roll",consumable,False),
 "A10":("front-cleaning-kit",consumable,True),"A11":("front-medical-bin",disposal,True),
 "A12":("front-general-bin",disposal,False),"A13":("clinic-exam-table",support_table,"exam"),
 "A14":("clinic-mouth-opener",clinic_tool,"opener"),"A15":("clinic-stethoscope",clinic_tool,"stethoscope"),
 "A16":("clinic-thermometer",clinic_tool,"thermometer"),"A17":("tcm-acupuncture-set",acupuncture),
 "A18":("tcm-treatment-table",support_table,"massage"),"A21":("surgery-anesthesia",anesthesia),
 "A23":("pharmacy-shelf",pharmacy_shelf),"A24":("pharmacy-workbench",workstation,"pharmacy"),
 "A26":("lab-blood-analyzer",analyzer,44,43,47,"blood"),
 "A27":("lab-urine-analyzer",analyzer,29,24,39,"urine"),
 "A29":("lab-cell-counter",analyzer,37,33,43,"count"),
 "A30":("imaging-dr",imaging,"DR"),"A31":("imaging-ct",imaging,"CT"),"A32":("imaging-mri",imaging,"MRI"),
 "A33":("imaging-endoscope",endoscope),"A34":("ward-nursing-station",workstation,"nursing"),
 "A36":("groom-adjustable-table",support_table,"grooming"),"A37":("groom-clipper",groom_tool,"clipper"),
 "A38":("groom-scissors-comb",groom_tool,"tools"),"A39":("groom-wash-basin",housekeeping,"wash"),
 "A40":("groom-drying-cabinet",housekeeping,"dryer"),"A41":("groom-disinfection-cabinet",housekeeping,"disinfect")
}


def recipes():
    def build(stem, function, parameters, model):
        function(model(), stem, *parameters)

    result={stem:partial(build,stem,function,parameters)
            for stem,function,*parameters in ASSET_RECIPES.values()}
    result["hospital-interior-kit"]=partial(build,"hospital-interior-kit",room_kits,())
    return result
