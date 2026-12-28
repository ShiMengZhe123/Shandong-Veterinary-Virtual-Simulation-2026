// 设备约束沿用 simulation.py 的教学状态机；本模块只负责输入提示和录像播放。
(() => {
  const node = id => document.getElementById(id);
  const fields = {
    authorize: ['教学凭据', '参照实验指导'],
    credit: ['充值积分', '1–10000'], debit: ['消费积分', '1–10000'],
    write: ['写入内容', '最多 8 字节'], write_control: ['控制字', '0–255'],
    encode: ['原文', 'UTF-8 文本'], decode: ['十六进制', '留空回读上次转码'],
    encode_access: ['教学编号', '0–65535'], decode_access: ['教学帧', '26 位或留空回读'],
    present_card: ['教学卡号', 'TRAINING-01'], grant_card: ['教学卡号', 'TRAINING-01'],
    select: ['目标标签', '按盘点结果填写'], channel: ['天线通道', '1–4，标签在通道 1'],
    security_range: ['连续块数', '1–8'], filter: ['筛选 AFI', '0–255'],
    afi: ['应用族标识', '0–255'], dsfid: ['格式标识', '0–255'],
    inventory_mode: ['寻卡模式', 'all 或 afi'], recognition_mode: ['识别方式', 'all 或 selected'],
    radio_mode: ['调制方式', 'ask 或 fsk'], retire_tag: ['预备或撤销', 'arm 或 cancel'],
    configure_tariff: ['每半小时积分', '1–20'], gate_exit: ['停留分钟数', '1–1440'],
    set_tag_config: ['广播间隔（毫秒）', '100–10000'],
    set_sensor: ['通道和读数', 'humidity_pct=62'], display: ['显示值', '最多 12 个字符'],
    set_actuator: ['执行器与状态', 'shade=on'], send_loopback: ['回显内容', '教学字符串']
  };
  for (const op of ['read_sensor', 'verify_sensor', 'api_command']) fields[op] = ['通道编号','humidity_pct'];
  for (const op of ['join_sensor', 'read_joined', 'leave_sensor', 'read_recovered']) fields[op] = ['节点编号','PM25'];
  const blockOps = new Set(['read', 'write', 'lock', 'security', 'security_range']);

  // 示例值来自本项目的教学状态机；核对时始终以本次操作日志为准。
  const references = {
    'e01-01': '同一卡号先刷卡再授权。比较两次门禁判定，复位后核对门锁关闭、授权仍在。',
    'e01-02': '读取 0 号块后尝试写入，检查只读拒绝。对照初始分配表和卡数据，说明为何授权由控制器保存。',
    'e01-03': '盘点取得卡号，再读 0 号块。区分射频识别得到的卡号和块内容。',
    'e01-04': '将两次刷卡记录拆成读卡器、控制器、门锁三列。控制器授权后需要重新刷卡才会触发门锁。',
    'e01-05': '先在串口配置选择波特率，打开后核对数据位和校验位。记录扫描列表，再核对关闭响应。',
    'e01-06': '先观察关闭状态下的寻卡拒绝，再打开串口重复扫描。若没有卡号，先核对端口状态。',
    'e01-07': '教学编号 23 可编码为 26 位数据。回读编号后翻转首位，并记录奇偶校验拒绝。',
    'e02-01': '记录发卡、充值、扣款和退卡四次状态。示例充值 30、消费 8 个模拟积分，退卡前核对余额 22。',
    'e02-02': '对照已分配块、总块数及每块字节数。教学卡划分为 4 个 8 字节数据块，不能据此推断实卡容量。',
    'e02-03': '盘点和教学验证后，在同一块写入并回读 DATA42，核对块号、数据和锁定状态。中文文本请按 UTF-8 字节数计。',
    'e02-04': '分别记录充值前、消费后与独立查询的余额。比较后两次响应；余额不足时应观察扣款拒绝。',
    'e02-05': '验证后写入控制字 42 再回读，分别核对控制字和布尔控制位。控制字范围为 0 到 255。',
    'e02-06': '验证后切换教学控制位，读取控制区，检查布尔值是否翻转，并与控制字数值分开记录。',
    'e02-07': '将识别、发卡、充值和消费分别记为四个事件。比较盘点所得标识与业务余额，说明两个环节的区别。',
    'e02-08': '在进程内串口打开后发起扫描，保存标签列表和碰撞标记，再核对关闭状态。',
    'e02-09': '打开模拟串口后盘点，记录标签数组长度和碰撞字段；在配套 C# 客户端中对照返回结构。',
    'e02-10': '仅使用内置教学凭据。按指导分别观察预期拒绝与正常验证响应，记录授权标志变化。',
    'e02-11': '输入 8 字节以内的文本后回读同一数据块，记录块号和编码后的字节数。用不同块号对照返回值。',
    'e02-12': '把发卡、充值和扣减分别看作一次调用。记录消费前后积分差额，在 C# 案例中核对返回值。',
    'e02-13': '核对验证状态和切换后的布尔标志，记录调用顺序。观察重复切换是否恢复初值。',
    'e02-14': '将 IoT 按 UTF-8 转为十六进制，再把生成结果还原。核对字母大小写和字节顺序。',
    'e02-15': '发卡并充值后连续消费两次。比较第一次的扣款和第二次的拒绝，说明一次性使用标志的作用。',
    'e02-16': '休眠与唤醒后分别盘点一次，比较列表长度，判断静默状态是否改变了可见性。',
    'e02-17': '增加第二张测试卡后盘点，观察碰撞标记和两个标识。选中 TRAINING-02 并核对返回的标识。',
    'e03-01': '借出后再次借阅同一本测试书，保留重复借阅拒绝。归还后核对借出标志复位。',
    'e03-02': '教学标签有效块号为 0 至 7。读取 0 号块后，用块号 8 验证越界提示，再改回 0 查询安全状态。',
    'e03-03': '盘点后将短文本写入指定块。以块号和返回文本相同作为核对依据。',
    'e03-04': '写入后锁定同一块，再尝试修改。对照拒绝原因与首次写入的内容。',
    'e03-05': '测试标签位于通道 1。可先选通道 2 比较空列表，再切回通道 1 盘点。',
    'e03-06': '借出和归还后分别读取借阅标志。检查同一书目编号对应的两次状态变化。',
    'e03-07': '修改模拟串口参数并打开，保存盘点结果，再关闭端口。核对端口配置在开关前后是否一致。',
    'e03-08': '将首次拒绝与打开串口后的成功盘点对比，区分端口关闭和标签不可见。',
    'e03-09': '打开串口、盘点、写入和回读，比较同一块的数据。完成后关闭串口，核对关闭响应。',
    'e03-10': '锁定后再次写入同一块，应收到拒绝。随后读取安全状态，核对锁定标志与原有数据。',
    'e03-11': '开启 afi 模式并用 0 筛选初始标签。更换筛选值再盘点，比较命中数量。',
    'e03-12': '先选通道 2 触发写入拒绝，再选通道 1，写入并回读相同块，说明通道与目标标签的关系。',
    'e03-13': '将盘点的标签标识与系统信息对应，记录总块数、每块容量、AFI 和 DSFID。',
    'e03-14': '将教学 AFI 设为 22，锁定后改为 33。检查拒绝及系统信息中的原值。',
    'e03-15': '写入 DSFID 后锁定，再尝试更改。系统信息应保留锁定前的数据格式标识。',
    'e03-16': '锁定 0 号块后查询起始块 0、数量 2。再把起始块改为 7，核对越界拒绝。',
    'e03-17': '先用 ask，检查不支持的调制方式被拒绝后回读。切换 fsk，比较同一码元的模拟载波表示。',
    'e03-18': '按 AFI 筛选，初始标识为 0。比较筛选值相同和不同时盘点返回的标签数。',
    'e03-19': '设置 AFI 后盘点，观察标签标识是否仍可见。可用可选操作锁定 AFI 并核对再次修改的反馈。',
    'e03-20': '设置数据格式标识后读取布局，检查 DSFID 已更新且 AFI 保留原值。',
    'e03-21': '查看教学标签总块数、块长度和已分配块，计算模拟数据区容量并记录标识字段。',
    'e03-22': '锁定目标块后读取该块的安全状态。通过可选连续查询与相邻未锁定块对比。',
    'e03-23': '将标签静默后执行盘点，核对可见列表；重新开始实验可还原教学初态。',
    'e03-24': '同一串口会话内先静默后唤醒，两次盘点结果分别记入报告，最后核对串口关闭。',
    'e03-25': '编码后输入 zz 观察格式拒绝，再留空回读上次编码，核对原文恢复。',
    'e04-01': '同一车辆重复入场应被拒绝。示例停留 65 分钟，按每 30 分钟向上取整，核对 3 个计费单位。',
    'e04-02': '对比教学识别码、模拟用户区和已分配块，区分标签标识及用户数据。',
    'e04-03': '从扫描结果复制完整标识到目标标签框，核对选择结果和扫描列表是否一致。',
    'e04-04': '仅对模拟标签操作。先预备并撤销，再预备并确认。比较前后两次盘点，说明撤销和确认的区别。',
    'e04-05': '选择盘点到的标签后，写入 8 字节以内的文本并读取同一块，检查返回内容。',
    'e04-06': '锁定后再次写入同一块，检查拒绝和安全状态。第一次写入的内容应保留。',
    'e04-07': '设置每半小时积分，再输入停车分钟数。以 3 积分、65 分钟为例，对照结算记录是否为 9 积分。',
    'e04-08': '打开后读取端口参数，再关闭并尝试盘点。解释为何端口已关闭时无法继续操作。',
    'e04-09': '打开串口后识别教学标签，核对扫描列表和碰撞标记，再关闭串口。',
    'e04-10': '添加第二个标签，设置 selected 模式。换选目标后再次盘点，比较可见标识。',
    'e04-11': '在串口会话内完成选择、写入与回读，记录目标、块号和返回文本。核对操作后端口已关闭。',
    'e04-12': '仅对模拟标签预备并确认注销。尝试读取该标签，记录拒绝原因，再关闭模拟端口。',
    'e04-13': '将教学标识作为文本转为十六进制，留空回读最近一次编码，核对字符序列是否一致。',
    'e05-01': '登记后签到两次，检查重复签到拒绝。签退后核对考勤记录仅包含有效事件。',
    'e05-02': '在模拟有源标签的数据块中写入设备备注，按同一块号回读核对，注意区分数据区与广播间隔。',
    'e05-03': '分别记录未登记及已静默时的拒绝原因。唤醒后再次签到，核对考勤事件数。',
    'e05-04': '配置进程内串口，核对可见有源标签列表，关闭后检查串口状态。',
    'e05-05': '盘点模拟有源标签，记录可见标识和碰撞字段。结合休眠实验解释空列表。',
    'e05-06': '读取原广播间隔，把数值改为 750 毫秒并回读。可尝试小于 100 的输入验证边界。',
    'e05-07': '静默后盘点应看不到该标签。唤醒时核对静默标志已解除。',
    'e05-08': '比较关闭串口、打开后静默和标签唤醒三个阶段，区分通信错误、空列表和有效响应。',
    'e05-09': '编码和还原短文本后，以 zz 验证错误反馈，记录非法十六进制与正常输入的差别。',
    'e06-01': '将 PM25 加入网络后读取，退出网络后再读一次，核对节点离网拒绝。',
    'e06-02': '读取空气温度与相对湿度，分别用 °C 和 % 记录。教学初值由当前实验场景提供。',
    'e06-03': '记录烟雾模拟读数及 ppm 单位。此通道为教学数据，实物报警阈值须依据设备资料另验。',
    'e06-04': '读取模拟振动速度并标注 mm/s。区分连续读数与开关量状态。',
    'e06-05': '查看红外运动检测布尔值，将检测和未检测分别解释为两种事件状态。',
    'e06-06': '输入要显示的字符，例如 26.5，比较回显。教学数码显示只保留前 12 个字符。',
    'e06-07': '连接后切换继电器，记录开关状态。再次切换验证能否恢复初始值。',
    'e06-08': '读取光栅遮挡标志，区分光束遮挡和人体运动检测两种输入。',
    'e06-09': '连接后确认往返响应。此处使用进程内教学通道，报告中区分模拟通信与现场网关。',
    'e06-10': '读取通道清单，记录编号、单位和设值范围，为后续读取和设置实验选择通道。',
    'e06-11': '输入 humidity_pct，核对返回的通道编号、读数和单位；也可查询 temperature_C 对照。',
    'e06-12': '例值 humidity_pct=62。设置后用 humidity_pct 回读。越界值应被拒绝，核对最后一次有效值。',
    'e06-13': '比较打开前、打开后和关闭后的发送反馈，核对进程内回显内容与字节数。',
    'e06-14': '分三次查看常开、触发、复位后的开关量状态，并与输入帧中的状态位核对。',
    'e06-15': '分别记录链路正常、遮挡和恢复时的 PM25 响应。区分链路受阻与节点退网。',
    'e06-16': '节点 PM25 加入前、加入后和离开后各读一次清单，比较节点数量和标识。',
    'e06-17': '查询版本及通道后，以 unknown 触发错误，再用 humidity_pct 核对有效读数。',
    'e06-18': '比较喷灌前后两次土壤水分读数。可用可选操作设置 shade=on 并回读执行器列表。'
  };

  function configure(lab) {
    const form = node('lab-command');
    const {op, block, value} = form.elements;
    const serial = form.querySelector('details');
    serial.hidden = !lab.steps.some(step => step.action === 'open');
    serial.open = false;
    let last = '';
    function selectInput() {
      const action = op.value;
      const field = fields[action];
      if (last !== action) value.value = '';
      last = action;
      const label = value.closest('label');
      label.hidden = !field;
      value.disabled = !field;
      if (field) {
        label.firstChild.textContent = field[0] + ' ';
        value.placeholder = field[1];
        value.title = field[1];
      }
      block.closest('label').hidden = !blockOps.has(action);
      block.placeholder = lab.protocol === '14443' ? '0–3' : '0–7';
    }
    op.onchange = selectInput;
    selectInput();
    const packets = node('packets');
    const consolePanel = packets.closest('section');
    form.after(consolePanel);
    const metadata = node('lesson-metadata');
    const title = document.createElement('h3');
    title.textContent = '实验参考与核对方法';
    const ref = document.createElement('p');
    ref.textContent = references[lab.id] || '核对输入值、状态变化和拒绝原因。';
    metadata.append(title, ref);
  }

  function stopVideo() {
    const player = node('basic-recording');
    if (!player) return;
    player.pause();
    player.removeAttribute('src');
    player.load();
    player.remove();
  }
  window.addEventListener('hashchange', () => {
    if (location.hash.split('?')[0] !== '#lab') {
      const panel = node('basic-demonstration');
      if (panel) panel.open = false;
      stopVideo();
    }
  });

  window.showBasicVideo = lab => {
    stopVideo();
    node('basic-demonstration')?.remove();
    if (!lab?.steps?.length) return;
    configure(lab);
    const panel = document.createElement('details');
    panel.id = 'basic-demonstration';
    const toggle = document.createElement('summary');
    toggle.textContent = '观看实验演示 · ' + lab.title;
    const message = document.createElement('p');
    message.setAttribute('role', 'status');
    panel.append(toggle, message);
    node('lab-scope').after(panel);
    panel.ontoggle = async () => {
      if (!panel.open) {
        stopVideo();
        return;
      }
      const path = '/portal/basic-video/' + encodeURIComponent(lab.id) + '.webm';
      message.textContent = '正在读取演示录像…';
      try {
        const response = await fetch(path, {method: 'HEAD'});
        if (!panel.isConnected || !panel.open) return;
        if (response.status === 404) {
          message.textContent = '本实验的实操录像暂未收录，可按下方指导操作。';
          return;
        }
        if (!response.ok) throw Error();
        if (node('basic-recording')) return;
        const player = document.createElement('video');
        player.id = 'basic-recording';
        player.controls = true;
        player.playsInline = true;
        player.preload = 'metadata';
        player.style.width = '100%';
        player.style.maxHeight = '65vh';
        player.setAttribute('aria-label', lab.title + '教学模拟实操录像');
        player.onerror = () => {
          if (player.isConnected) message.textContent = '录像载入失败，请收起后重新打开。';
        };
        panel.append(player);
        message.textContent = '教学模拟实操录像 · 可暂停或拖动进度条核对操作。';
        player.src = path;
      } catch {
        if (panel.isConnected) message.textContent = '无法访问录像服务，请检查连接后重试。';
      }
    };
  };
})();
