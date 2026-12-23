// Strict stand-in for the documented FormApp methods used by the script.
const fs=require('fs'),vm=require('vm'); const items=[]; const log=[]; let accepting=null;
const chk=(c,m)=>{if(!c) throw new Error(m)};
function item(type,extra){const it={type,title:null,required:null}; const o={
 setTitle(t){chk(typeof t==='string'&&t,'title');it.title=t;return o}, setHelpText(t){chk(typeof t==='string','help');it.help=t;return o}, ...extra(it,()=>o)}; if(type!=='page') o.setRequired=b=>{chk(typeof b==='boolean','req');it.required=b;return o}; o._it=it; items.push(it); return o}
const choice=(it,self)=>({setChoiceValues(v){chk(Array.isArray(v)&&v.length&&new Set(v).size===v.length&&v.every(x=>typeof x==='string'&&x),'choices');it.choices=v;return self()},showOtherOption(b){it.other=b;return self()}});
const form={setDescription(){return form},setCollectEmail(){return form},setProgressBar(){return form},setConfirmationMessage(){return form},setAcceptingResponses(b){accepting=b;return form},getEditUrl:()=>'e',getPublishedUrl:()=>'p',
 addMultipleChoiceItem:()=>item('mc',(it,s)=>({...choice(it,s),createChoice(v,n){chk(n==='SUBMIT'||n._it.type==='page','nav');return {v,n}},setChoices(c){it.choices=c.map(x=>x.v);return s()}})),
 addCheckboxItem:()=>item('cb',choice), addPageBreakItem:()=>item('page',()=>({})), addParagraphTextItem:()=>item('para',()=>({})), addDateItem:()=>item('date',()=>({})),
 addTextItem:()=>item('text',(it,s)=>({setValidation(v){chk(v.built,'validation');it.validation=v;return s()}})),
 addScaleItem:()=>item('scale',(it,s)=>({setBounds(l,u){chk([0,1].includes(l)&&u>=3&&u<=10,'bounds');it.bounds=[l,u];return s()},setLabels(a,b){it.labels=[a,b];return s()}}))};
const FormApp={create(t){chk(t,'t');return form},PageNavigationType:{SUBMIT:'SUBMIT'},createTextValidation(){const v={requireNumber(){return v},requireNumberGreaterThanOrEqualTo(a){chk(typeof a==='number','low');v.r=[a,null];return v},requireNumberLessThanOrEqualTo(b){chk(typeof b==='number','high');v.r=[null,b];return v},requireNumberBetween(a,b){chk(a<=b,'range');v.r=[a,b];return v},build(){return {built:true,...v}}};return v}};
vm.runInNewContext(fs.readFileSync(process.argv[2],'utf8')+'\ncreateQuestionnaire();',{FormApp,Logger:{log:x=>log.push(x)}});
console.log(JSON.stringify({accepting,items}));
