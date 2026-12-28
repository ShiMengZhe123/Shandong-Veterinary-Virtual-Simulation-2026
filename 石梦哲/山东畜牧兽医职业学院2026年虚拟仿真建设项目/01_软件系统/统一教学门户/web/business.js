// Two course entries share the same per-learner C# history.
const groups = [
  ['parts','应用拆解', [
    ['mall','智慧商城','登记商品与货架，核对库存、会员结算和环境预警。'],
    ['card','校园一卡通','核对充值、消费、考勤及挂失后的交易限制。'],
    ['residence','小区门禁','登记住户卡，比较正常和停用状态下的通行结果。'],
    ['parking','停车场管理','为车牌发卡，核对道闸状态和销卡后的反馈。']
  ]],
  ['integrated','综合开发', [
    ['access','门禁管理','分配和撤销权限，操作门锁并验证拒绝通行。'],
    ['staff','人员管理','登记人员与会议，签到、签退并核对出勤。'],
    ['vehicle','车辆计数','按车卡记录出入，检查在场数和车辆明细。'],
    ['campus','校园一卡通','分别在食堂、澡堂和商店消费，核对卡内余额。'],
    ['asset','资产管理','登记资产标签，检测并注销后复查标签状态。'],
    ['warehouse','智能仓储','设置货仓、登记商品，核对出入库和温度、震动读数。']
  ]]
];

export function mountCases(container,{iot,el,button,user,errorMessage}){
  if(container.childElementCount)return;
  for(const [key,title,items] of groups){
    const group=el('section','','case-group');
    group.dataset.rfidGroup=key;
    const choices=el('div','','actions');
    const desk=el('section','','case-desk');
    desk.hidden=true;
    let selected=null, pending=false, selectCommand, current;
    for(const item of items){
      const tab=button(item[1],async()=>{
        if(pending)return;
        selected=item;
        for(const child of choices.children)child.setAttribute('aria-pressed',String(child===tab));
        desk.hidden=false;
        desk.replaceChildren(el('p','正在读取本人实训进度…'));
        await transact('read');
      });
      tab.dataset.case=item[0];
      choices.append(tab);
    }
    group.append(el('h3',title),choices,desk);
    container.append(group);

    async function transact(operation,action){
      if(pending)return;
      pending=true;
      const last=selectCommand?.value;
      choices.inert=desk.inert=true;
      desk.setAttribute('aria-busy','true');
      try{
        current=await iot('business',{case:selected[0],operation,action,revision:current?.revision});
        render(operation==='apply'?last:null);
      }catch(error){
        const notice=el('p',errorMessage(error),'case-error');
        notice.setAttribute('role','alert');
        desk.replaceChildren(notice,button('重新读取',()=>transact('read')));
      }finally{
        pending=false;
        choices.inert=desk.inert=false;
        desk.removeAttribute('aria-busy');
      }
    }
    function render(last){
      const summary=el('p',selected[2]);
      const form=el('form','','case-form');
      const command=el('label','业务操作');
      selectCommand=el('select');
      for(const spec of current.commands)selectCommand.add(new Option(spec.name,spec.name));
      if(last)selectCommand.value=last;
      command.append(selectCommand);
      const fields=el('div','','case-fields');
      const submit=el('button','执行操作','primary');
      submit.type='submit';
      const refresh=()=>{
        fields.replaceChildren();
        const spec=current.commands[selectCommand.selectedIndex];
        const defaults=spec.example.split(':').slice(1);
        spec.fields.forEach((name,index)=>{
          const label=el('label',name);
          const input=el('input');
          input.required=true;
          input.maxLength=60;
          input.pattern='[^:]+';
          input.title='输入内容请勿包含英文冒号';
          input.value=defaults[index];
          label.append(input);
          fields.append(label);
        });
      };
      selectCommand.onchange=refresh;
      refresh();
      form.append(command,fields,submit);
      form.onsubmit=event=>{
        event.preventDefault();
        const args=[...fields.querySelectorAll('input')].map(input=>input.value.trim());
        transact('apply',[selectCommand.value,...args].join(':'));
      };
      const feedback=el('p',current.message,current.ok?'case-success':'case-error');
      feedback.setAttribute('role','status');
      const readings=el('dl','','case-state');
      for(const [key,value] of Object.entries(current.state)){
        const cell=el('div');
        cell.append(el('dt',key),el('dd',String(value)));
        readings.append(cell);
      }
      const log=el('details');
      log.append(el('summary','本轮操作记录（'+current.events.length+'）'));
      const list=el('ol');
      for(const event of current.events)list.append(el('li',event.command+' · '+event.message,event.ok?'':'case-error'));
      log.append(list);
      const tools=el('div','','actions');
      for(const [key,title] of [['csharp-business','案例源码'],['csharp-guide','开发指导']]){
        const link=el('a',title);
        link.href='/portal/source/'+key;
        link.download=key==='csharp-business'?'BusinessCases.cs':'专项开发实训.md';
        tools.append(link);
      }
      if(user.role==='reviewer'){
        submit.disabled=true;
        feedback.textContent='验收观察身份可浏览操作和教学资源。请使用教师或学生身份执行案例。';
      }else if(current.events.length){
        tools.append(button('新一轮实训',()=>{
          if(confirm('本轮记录将归档，确定重新开始本案例？'))return transact('restart');
        }));
      }
      desk.replaceChildren(summary,form,feedback,readings,log,tools);
    }
  }
}
