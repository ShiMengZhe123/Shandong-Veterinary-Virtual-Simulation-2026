// 设备参数来自招标文件第 28–29 页。设备指标与课堂模拟输入相互独立。
const equipment = [
  ['工作频率', '125 kHz、13.56 MHz、900 MHz、2.4 GHz。核对模块铭牌与天线频段。'],
  ['工作协议', 'ISO 18000-2、ISO 14443、ISO 15693、ISO 18000-3、ISO 18000-6C、18000-4。ISO 18000-3 独立协议能力待原理板及厂商资料确认。'],
  ['自动应答', '低频 ID、13.56 MHz 近场、900 MHz 与 2.4 GHz 远场。观察入场、离场及多卡应答。'],
  ['感应区域', '系统要求为低频及 14443 在 10 cm 内，15693 为 30 cm，900 MHz 在 1 m 内，2.4 GHz 在 10 m 以上。按天线、方向与标签另记实测范围。'],
  ['电脑接口', 'RS232。核对接头、线序、电平、驱动及串口号，串口配置以配套板卡手册为准。'],
  ['接入电源', '直流 5 V。先核对供电接口、极性及板卡标识。'],
  ['电子标签', '125K、ISO 14443、ISO 15693、IEC 18000-6C 标准卡各 5 个，2.4G 标准卡 2 个。逐套核对数量及类型。'],
  ['低频模块', '125 kHz，ISO 18000-2，一体天线，EM、TK 及兼容卡。自动寻卡后串口或 USB 输出序列号，模块读写距离 10–50 mm。'],
  ['高频近场模块', '13.56 MHz，ISO 14443 Type A。直流 5 V、0–60 ℃、射频功率 100–300 mW，最大距离 100 mm。核对标签检测、存储区及读写。'],
  ['ISO 15693 原理板', '13.56 MHz，板载天线、天线测试、多串口、RS232 115200 bit/s、距离最大 30 cm。按手册逐个核对 11 个探针与编码、载波、调制、调制载波、功放、回波、FSK 和 ASK 解调等测点。'],
  ['超高频模块', '840–960 MHz 可选，跳频、定频或软件调整，0–26 dBm，最高 57600 bit/s。EPC Gen2 / 18000-6C 多标签，板载或棒状天线 15 cm–1 m，6 dBi 板状天线 3–5 m。读写、授权及格式化能力待实物核对。'],
  ['微波有源模块', '2.400–2.525 GHz，ISO 18000-4，板载天线全方向接收有源卡广播。距离 0–100 m 可调，温度 −20–70 ℃，相对湿度不超过 90%。'],
  ['场强检测板', '13.56 MHz，0–60 ℃，观察读写器射频场强变化，辅助判断天线工作状态。'],
  ['天线信号探测板', '13.56 MHz，支持 ISO 14443 和 ISO 15693。捕获读写器原始编码，用示波器比较远近两处信号。']
];

const field = (name, label, start, min, max) => ({name, label, start, min, max});
const number = (label, start, min, max) => field('a', label, start, min, max);
const other = (label, start, min, max) => field('b', label, start, min, max);
const text = (label, start) => field('text', label, start);
const block = field('block', '块号（0–7）', 0, 0, 7);
const count = field('count', '连续块数', 2, 2, 8);
const value = number('标识值（0–255）', 12, 0, 255);
const amplifier = [number('输入幅度（相对值）', 20, 1, 100), other('电压增益（倍）', 3, 1, 10)];
const controls = {
  modulate: ['生成包络', text('二进制序列', '100101')],
  amplify: ['比较功率', ...amplifier],
  clip: ['检测削顶', ...amplifier],
  fsk: ['频率判决', text('每窗周期数（2 或 4）', '2,4,4,2')],
  ask: ['幅度判决', text('各窗幅度（0–100）', '18,73,96,38'), number('门限（含）', 50, 1, 100)],
  angle: ['计算投影', number('线圈法向夹角（°）', 45, 0, 90)],
  inventory: ['盘存', number('在场卡数（1–2）', 2, 1, 2)],
  scan: ['盘存'], quiet: ['静默'], ready: ['恢复就绪'],
  select: ['选择标签', number('目标编号（1–2）', 1, 1, 2)],
  afi: ['写入 AFI', value], lock_afi: ['锁定模拟 AFI'], filter: ['筛选盘存', value],
  read: ['读取单块', block], write: ['写入单块', block, text('内容（最多 8 字节）', 'RFID')],
  lock: ['锁定模拟块', block], reads: ['读取多块', block, count],
  writes: ['写入多块', block, text('各块文本（逗号分隔）', 'A01,B02')],
  dsfid: ['写入 DSFID', value], lock_dsfid: ['锁定模拟 DSFID'],
  info: ['系统信息'], security: ['查询多块状态', block, count],
  channel: ['切换通道', number('天线通道（1–4）', 2, 1, 4)],
  presence: ['感应读取', number('在场 1 / 离场 0', 1, 0, 1)],
  broadcast: ['接收广播', number('广播周期（毫秒）', 1000, 100, 10000), other('观测时长（毫秒）', 5000, 100, 60000)],
  register: ['登记一号卡'], switch: ['刷练习卡', number('卡号（1–2）', 1, 1, 2)], revoke: ['撤销登记'],
  mark: ['设置监控标记'], gate: ['通过检测区'], checkout: ['模拟结算'],
  distance: ['计算衰减', number('间距（线圈半径的倍数）', 1, 0, 10)],
  sweep: ['轮询天线', number('一号卡通道', 1, 1, 4), other('二号卡通道', 3, 1, 4)],
  decode: ['双相解码', text('返回电平序列', '01101001')],
  depth: ['计算调制系数', number('高幅度', 100, 1, 100), other('低幅度', 40, 0, 100)],
  compare: ['比较幅度', number('参考幅度', 80, 1, 100), other('比较幅度', 60, 0, 100)],
  reset: ['复位仿真'],
  observation: ['保存现场手记', field('equipment', '设备型号与编号', ''), field('note', '接线、读数及单位', '')]
};

function serialPanel(el, button, errorMessage) {
  const panel = el('details', '', 'rf-serial');
  const settings = el('div', '', 'actions');
  const status = el('p', '仅接收本机串口字节，显示最近 64 字节。请使用教学设备，先核对厂家串口配置。');
  const output = el('output');
  let port, reader, opening = false, stopped = false;
  function choice(title, options) {
    const label = el('label', title);
    const select = el('select');
    for (const [name, value] of options) select.add(new Option(name, value));
    label.append(select);
    settings.append(label);
    return select;
  }
  const baud = choice('波特率', [115200,57600,38400,19200,9600,4800,2400,1200].map(v => [v, v]));
  const bits = choice('数据位', [['8',8],['7',7]]);
  const parity = choice('校验', [['无','none'],['偶','even'],['奇','odd']]);
  const stop = choice('停止位', [['1',1],['2',2]]);
  const inputs = [...settings.querySelectorAll('select')];
  function busy(value) {
    open.disabled = value;
    close.disabled = !value;
    for (const item of inputs) item.disabled = value;
  }
  function disconnect() {
    stopped = true;
    if (reader) reader.cancel().catch(() => {});
    output.textContent = '';
  }
  async function connect() {
    if (opening || port) return;
    opening = true;
    stopped = false;
    busy(true);
    output.textContent = '';
    status.textContent = '请在浏览器中选择授权的教学串口。';
    try {
      port = await navigator.serial.requestPort();
      if (stopped) return;
      await port.open({baudRate:Number(baud.value), dataBits:Number(bits.value), parity:parity.value, stopBits:Number(stop.value)});
      status.textContent = '已连接，等待读写器主动上报。需要轮询的设备须使用原厂上位机发送指令。';
      const data = [];
      let total = 0;
      reader = port.readable.getReader();
      while (!stopped) {
        const {value, done} = await reader.read();
        if (stopped || done) break;
        total += value.byteLength;
        data.push(...value.slice(-64));
        data.splice(0, Math.max(0, data.length - 64));
        status.textContent = '已接收 ' + total + ' 字节 · 原始十六进制';
        output.textContent = data.map(n => n.toString(16).padStart(2, '0')).join(' ');
      }
      status.textContent = '已停止接收。';
    } catch (error) {
      status.textContent = error.name === 'NotFoundError' ? '未选择设备。' :
        '串口连接或读取失败，请检查授权、设备连接和占用情况。' + errorMessage(error);
    } finally {
      reader?.releaseLock();
      reader = null;
      if (port?.readable || port?.writable) await port.close().catch(() => { status.textContent = '串口关闭失败，请检查设备。'; });
      port = null;
      opening = false;
      busy(false);
      if (stopped) status.textContent = '已停止接收。';
    }
  }
  const open = button('选择串口并接收', connect);
  const close = button('断开', disconnect);
  busy(false);
  panel.append(el('summary','实物联调 · 本机串口接收'), el('p','先按说明书断电接线，核对 5 V 电源、RS232 线序、探针和地线位置。原理板为 115200 bit/s，其余设置需查设备手册。原始数据仅在当前页面显示。'));
  if (navigator.serial) panel.append(settings, open, close, status, output);
  else panel.append(el('p','当前浏览器不支持串口，请用桌面版 Chrome 或 Edge 通过安全连接访问。'));
  panel.addEventListener('toggle', () => { if (!panel.open) disconnect(); });
  return {panel, disconnect};
}

function makeBench({iot, user, el, button, errorMessage}, area) {
  const serial = serialPanel(el, button, errorMessage);
  let lessons = [], records = [], lesson, action, pending = false, valid = true;
  const select = el('select');
  select.id = 'rf-lesson';
  const label = el('label', '选择硬件实验');
  label.append(select);
  const principle = el('p');
  const diagram = el('ol','','rf-wire');
  diagram.setAttribute('aria-label', '设备功能接线图');
  const guide = el('p', '', 'rf-guide');
  const controlsBar = el('div','','actions');
  const form = el('form','','actions');
  form.id = 'rf-input';
  const status = el('p','','rf-result');
  status.setAttribute('role','status');
  const chart = el('div','','rf-bars');
  const log = el('div','','rf-log');
  const logTitle = el('h3','我的实验记录 · 最近 30 条');
  const history = el('aside');
  history.append(logTitle, log);
  const notes = el('details');
  const fieldForm = el('form');
  notes.append(el('summary','实物联调 · 现场手记'), el('p','记录仪器、测点与实测值，保留原始波形和教师签字单独验收。'), fieldForm);
  const left = el('article');
  const grid = el('div','','rf-work');
  grid.append(left,history);
  const reset = button('复位仿真', () => {
    if (confirm('只复位当前实验的模拟设备，已保存的实验记录会保留。确认复位？')) return submit('reset', {});
  });
  reset.id = 'rf-reset';
  const top = el('div','','actions spread');
  top.append(label, reset);
  const readOnly = user.role === 'reviewer';
  serial.panel.hidden = readOnly;
  function showLog() {
    const rows = records.filter(row => row.lesson === lesson.id);
    log.replaceChildren();
    if (!rows.length) log.append(el('p','本项尚无记录。执行操作后自动保存。'));
    for (const row of rows.slice(0,30)) {
      const line = el('article');
      const [name,...fields] = controls[row.action];
      const time = new Date(row.created.replace(' ', 'T')+'Z').toLocaleString('zh-CN');
      line.append(el('small',time), el('strong',name));
      for (const field of fields) line.append(el('p', field.label + ' · ' + row.args[field.name]));
      line.append(el('p',row.result));
      log.append(line);
    }
    log.scrollTop = 0;
  }
  function buildForm(form, operation) {
    const [name,...fields] = controls[operation];
    form.replaceChildren();
    for (const field of fields) {
      const label = el('label',field.label);
      const input = el('input');
      input.required = true;
      input.name = field.name;
      input.value = field.start;
      if (field.min !== undefined) {
        input.type = 'number';
        input.min = field.min;
        input.max = field.max;
      } else input.maxLength = 160;
      label.append(input);
      form.append(label);
    }
    const run = el('button',operation === 'observation' ? name : '模拟执行 · ' + name,'primary');
    run.type = 'submit';
    run.disabled = readOnly;
    form.append(run);
    form.onsubmit = event => {
      event.preventDefault();
      submit(operation, Object.fromEntries(new FormData(form)));
    };
  }
  async function submit(op, args) {
    if (pending || !valid || readOnly) return;
    pending = true;
    area.inert = true;
    status.textContent = '正在保存操作…';
    chart.replaceChildren();
    try {
      const revision = records.find(r => r.lesson === lesson.id)?.revision || 0;
      const row = await iot('rfid-bench', {lesson:lesson.id,action:op,revision,args});
      if (!valid) return;
      records.unshift(row);
      const older = records.filter(r => r.lesson === lesson.id).slice(30);
      if (older.length) records = records.filter(r => !older.includes(r));
      status.textContent = row.result;
      const max = Math.max(...row.samples, 1);
      for (const value of row.samples) {
        const bar = el('span',String(value));
        bar.style.setProperty('--level', (value / max * 100) + '%');
        chart.append(bar);
      }
      if (op === 'observation') fieldForm.reset();
      showLog();
    } catch (error) {
      status.textContent = errorMessage(error);
    } finally {
      area.inert = false;
      pending = false;
    }
  }
  function showLesson() {
    lesson = lessons.find(row => row.id === Number(select.value));
    principle.textContent = lesson.principle;
    diagram.replaceChildren(...lesson.diagram.split(/ ([→←⇄]) /).map((part,index)=>el('li',part,index%2?'rf-arrow':'')));
    guide.textContent = lesson.guide;
    action = lesson.actions[0];
    controlsBar.replaceChildren(...lesson.actions.map(key => {
      const control = button(controls[key][0], () => {
        action = key;
        update();
      });
      control.dataset.op = key;
      return control;
    }));
    controlsBar.hidden = lesson.actions.length === 1;
    function update() {
      for (const control of controlsBar.children) control.setAttribute('aria-pressed', String(control.dataset.op === action));
      buildForm(form, action);
      chart.replaceChildren();
      status.textContent = readOnly ? '观察身份可查阅指导。请切换师生账号进行实验。' : '';
    }
    update();
    fieldForm.reset();
    notes.open = false;
    showLog();
  }
  async function load() {
    area.replaceChildren(el('p','正在读取实验指导及记录…'));
    try {
      const result = await iot('rfid-bench');
      if (!valid) return;
      ({lessons, records} = result);
      select.replaceChildren(...lessons.map(row=>new Option(row.id+' · '+row.title, row.id)));
      select.onchange = showLesson;
      reset.disabled = readOnly;
      notes.hidden = readOnly;
      buildForm(fieldForm, 'observation');
      left.append(top, principle, diagram, el('small','功能接线示意 · 端子及测点编号以随附原理板手册为准。'),
        guide, controlsBar, form, status, chart, serial.panel, notes);
      area.replaceChildren(el('p','教学仿真 · 归一化信号和八字节教学块用于原理演练。现场操作需单独核验。'), grid);
      showLesson();
    } catch (error) {
      area.replaceChildren(el('p','硬件教学台加载失败，'+errorMessage(error)),button('重新读取',load));
    }
  }
  load();
  return {disconnect:serial.disconnect, dispose:() => {valid=false; serial.disconnect();}};
}

let active;
export function mountRfid(context) {
  const {el, button, user} = context;
  const panel = document.getElementById('rfid-panel');
  if (active && active.user === user) return;
  active?.dispose();
  const protocols = [document.getElementById('rfid-protocol').closest('label'),
    document.getElementById('rfid-search').closest('label'), document.getElementById('rfid-scope'),
    document.getElementById('rfid-lessons')];
  const cases = document.getElementById('rfid-cases');
  const tabs = el('div', '', 'rf-sections actions');
  tabs.setAttribute('aria-label', 'RFID 教学内容');
  const area = el('section','','rf-area');
  const details = el('section','','rf-reference');
  for (const [title, content] of equipment) {
    const item = el('article');
    item.append(el('h3', title), el('p', content));
    details.append(item);
  }
  const principles = el('section','','rf-reference');
  for (const [title, content] of [
    ['低频识别', '125 kHz 一体天线感应到卡片后，模块将标识传给电脑。在硬件实验 25 比较卡片移入和移出。'],
    ['高频标签', '13.56 MHz 读写器提供射频场，标签通过负载调制回应。先观察调制与解调，再比较 14443、15693 的盘存与选卡。'],
    ['超高频盘存', '无源标签以反向散射返回标识。多个标签可能同时在场，实验 24 先盘存，再选择目标读写。'],
    ['有源微波标签', '2.4 GHz 有源卡周期发送，观测窗与广播间隔共同影响接收数量。实验 26 可调整这两个参数。'],
    ['信号测量', '以同一触发条件对照编码、调制、功率放大和返回信号。实验 29、33 分别考察相对距离与场强读数。'],
    ['存储与锁定', 'AFI 便于筛选应用，DSFID 描述数据格式，块号定位数据。练习锁定后再次写入，检查拒绝结果。']
  ]) {
    const item = el('article');
    item.append(el('h3',title),el('p',content));
    principles.append(item);
  }
  let bench;
  const items = [['devices','设备认知'],['principles','工作原理'],['hardware','硬件实验（33）'],['protocol','协议与指令'],
    ['#code?language=C%23','专项开发'],['parts','应用拆解'],['integrated','综合案例'],['#code?language=Android','Android 实训']];
  function activate(key) {
    for (const tab of tabs.children) if (tab.tagName === 'BUTTON') tab.setAttribute('aria-pressed',String(tab.dataset.tab === key));
    for (const node of protocols) node.hidden = key !== 'protocol';
    details.hidden = key !== 'devices';
    principles.hidden = key !== 'principles';
    area.hidden = key !== 'hardware';
    if (key === 'hardware') bench ||= makeBench(context, area);
    else bench?.disconnect();
    if (cases) {
      cases.hidden = !['parts','integrated'].includes(key);
      cases.dataset.selected = key;
    }
  }
  for (const [key, title] of items) {
    const tab = key.startsWith('#') ? el('a', title, 'button') : button(title, () => activate(key));
    if (tab.tagName === 'A') tab.href = key;
    tab.dataset.tab = key;
    tabs.append(tab);
  }
  panel.querySelector('header').after(tabs, area, details, principles);
  activate('protocol');
  function stop() { bench?.disconnect(); }
  const observer = new MutationObserver(() => {
    if (panel.hidden || document.getElementById('workspace').hidden) stop();
  });
  for (const node of [panel, document.getElementById('workspace')]) observer.observe(node, {attributeFilter:['hidden']});
  window.addEventListener('pagehide',stop);
  active = {user, dispose() {
    observer.disconnect();
    window.removeEventListener('pagehide',stop);
    bench?.dispose();
    for (const node of [tabs, area, details, principles]) node.remove();
  }};
}
