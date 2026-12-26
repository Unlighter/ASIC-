"use strict";
// A small line-oriented parser for the byte language in programs/*.rpy.
// Keep the browser offline. Neither the parser nor the simulator evaluates JS.
const compileRelay = source => {
  if(source.length>8192) throw Error("Source exceeds 8192 characters");
  const fail=(n,message)=>{throw Error("Line "+n+" · "+message)};
  const names=new Set(), lines=[];
  const precedence=new Map([["<",1],["==",1],["|",2],["^",3],["&",4],
                            ["<<",5],[">>",5],["+",6],["-",6]]);
  const identifier=/^[A-Za-z_]\w*$/;
  const reserved=new Set("False None True and as assert async await break class continue def del elif else except finally for from global if import in is lambda nonlocal not or pass raise return try while with yield".split(" "));
  const variable=x=>identifier.test(x)&&!reserved.has(x);
  source.split(/\r?\n/).forEach((line,index)=>{
    const n=index+1, code=line.split("#")[0].trimEnd();
    if(!code) return;
    if(code.includes("\t")) fail(n,"Indent with spaces");
    const tokens=code.match(/0[xX][\da-fA-F]+|0[bB][01]+|0[oO][0-7]+|\d+|[A-Za-z_]\w*|(?:<<|>>|[-+^&|=])=|<<|>>|\S/g);
    let i=0;
    const take=t=>tokens[i]===t && ++i;
    const need=t=>{if(!take(t))fail(n,"Expected "+t)};
    function expression(min=1) {
      const token=tokens[i++];
      let node;
      if(token==="(") {node=expression();need(")")}
      else if(token==="~") node={op:"not",a:expression(7)};
      else if(/^(0|[1-9]\d*|0[xbo][a-f0-9]+)$/i.test(token)) node={value:Number(token)};
      else if(token&&variable(token)){
        if(take("(")){
          const args=[];
          if(!take(")")){
            do {args.push(expression())} while(take(","));
            need(")");
          }
          node={call:token,args};
        } else node={name:token};
      } else fail(n,"Expected a byte expression");
      let compared=false;
      while(precedence.get(tokens[i])>=min){
        const op=tokens[i++], p=precedence.get(op);
        if(p===1 && compared) fail(n,"Split chained comparisons");
        compared=p===1;
        node={a:node,op,b:expression(p+1)};
      }
      return node;
    }
    const item={n,indent:code.length-code.trimStart().length};
    const first=tokens[0];
    if(take("if")||take("while")||take("else")){
      item.kind=first;
      if(first!=="else" && !(first==="while" && take("True"))) item.expr=expression();
      need(":");
    } else if(take("break")||take("continue")) item.kind=first;
    else if(variable(first)&&/^(?:<<|>>|[-+^&|])?=$/.test(tokens[1])){
      names.add(first);
      item.dst=first;
      item.kind=tokens[1];
      i=2;
      item.expr=expression();
    } else {
      item.kind="action";
      item.expr=expression();
    }
    if(i!==tokens.length) fail(n,"Unexpected "+tokens[i]);
    lines.push(item);
  });

  let pos=0;
  function block(parent){
    const indent=lines[pos]?.indent;
    if(indent===undefined||indent<=parent) fail(lines[pos-1]?.n||1,"Expected an indented block");
    const items=[];
    while(pos<lines.length&&lines[pos].indent>=indent){
      const item=lines[pos++];
      if(item.indent!==indent) fail(item.n,"Unexpected indentation");
      if(item.kind==="else"){
        const cond=items.at(-1);
        if(cond?.kind!=="if"||cond.other) fail(item.n,"Unexpected else");
        cond.other=block(indent);
        continue;
      }
      if(["while","if"].includes(item.kind)) item.body=block(indent);
      items.push(item);
    }
    return items;
  }
  if(!lines.length||lines[0].indent) fail(lines[0]?.n||1,"Expected a top-level statement");
  const tree=block(-1);
  if(names.size>8) throw Error("More than eight variables");
  const regs=new Map([...names].sort().map((name,i)=>[name,"r"+i]));
  const asm=["# "+[...regs].map(([k,v])=>k+" = "+v).join(", ")], origin=[];
  let serial=0, n=1;
  const label=()=>"L"+ ++serial;
  function emit(...parts){
    const text=parts.join(" ");
    if(!text.endsWith(":")) origin.push(n);
    asm.push(text);
  }
  function literal(node,min=0,max=255){
    if(!Number.isInteger(node.value)||node.value<min||node.value>max)
      fail(n,"Expected a literal from "+min+" to "+max);
    return node.value;
  }
  function operand(node,depth=0){
    if(node.name&&regs.has(node.name))return regs.get(node.name);
    if(7-depth<regs.size) fail(n,"Register pressure exceeds eight bytes");
    const tmp="r"+(7-depth);
    write(node,tmp,depth+1);
    return tmp;
  }
  function binary(dst,op,b,depth){
    if(op==="<<"||op===">>"){
      for(let k=literal(b,0,7);k;k--) emit(op==="<<"?"shl":"shr",dst);
      return;
    }
    const inst={"+":"add","-":"sub","&":"and","|":"or","^":"xor","==":"eq","<":"lt"}[op];
    if(b.value!==undefined && ["+","-","^","&"].includes(op)){
      const value=literal(b);
      if(op==="-") emit("addi",dst,(-value)&255);
      else emit(inst+"i",dst,value);
    } else emit(inst,dst,operand(b,depth));
  }
  function write(node,dst,depth=0){
    if(node.name){
      if(!regs.has(node.name)) fail(n,"Unknown byte "+node.name);
      if(regs.get(node.name)!==dst) emit("mov",dst,regs.get(node.name));
    } else if(node.value!==undefined) emit("li",dst,literal(node));
    else if(node.op){
      write(node.a,dst,depth);
      if(node.op==="not") emit("not",dst);
      else binary(dst,node.op,node.b,depth);
    } else {
      const {call,args}=node;
      if(!args.length&&/^recv_[ab]$/.test(call)) emit("recv",dst,call.at(-1));
      else if(!args.length&&["probe","pins","flags","ticklo","tickhi","pads"].includes(call))emit("read",dst,call);
      else if(args.length===1&&["swap","rol","ror","reverse"].includes(call)){
        write(args[0],dst,depth);emit(call,dst);
      } else if(args.length===2&&call==="fold"){
        write(args[0],dst,depth);emit(call,dst,operand(args[1],depth));
      } else fail(n,"Invalid byte function "+call);
    }
  }
  const reads=(x,name)=>x&&(x.name===name||x.call===name||reads(x.a,name)||reads(x.b,name)||x.args?.some(arg=>reads(arg,name)));
  function compile(body,loop){
    for(const item of body){
      n=item.n;
      const {kind,dst,expr}=item;
      if(dst){
        const reg=regs.get(dst);
        if(kind!=="=")binary(reg,kind.slice(0,-1),expr,0);
        else if(reads(expr,dst))emit("mov",reg,operand(expr));
        else write(expr,reg);
      } else if(kind==="if"||kind==="while"){
        const head=label(),done=label(),repeat=kind==="while";
        if(repeat) emit(head+":");
        if(expr) emit("jz",operand(expr),repeat?done:head);
        compile(item.body,repeat?{head,done}:loop);
        n=item.n;
        if(repeat){
          emit("jump",head);
          if(expr||asm.includes("jump "+done)) emit(done+":");
        } else {
          if(item.other)emit("jump",done);
          emit(head+":");
          if(item.other){compile(item.other,loop);emit(done+":")}
        }
      } else if(kind==="break"||kind==="continue"){
        if(!loop) fail(n,"Loop control outside a loop");
        emit("jump",kind==="break"?loop.done:loop.head);
      } else {
        const {call,args=[]}=expr;
        const [a,b]=args;
        if(/^send_[ab]$/.test(call)&&args.length===1) emit("send",operand(a),call.at(-1));
        else if(call==="drive"&&args.length===2)emit("out",operand(a),literal(b,0,15));
        else if(call==="wait"&&args.length===2)emit("wait",literal(a,0,4),literal(b,0,1));
        else if(call==="delay"&&args.length===1)emit("delay",literal(a,3,4097));
        else if(call==="halt"&&!args.length)emit("halt");
        else fail(n,"Invalid action");
      }
    }
  }
  compile(tree);
  if(!/^(jump |halt)/.test(asm.at(-1)))emit("halt");
  if(origin.length>64)fail(origin[64],"Program exceeds 64 words");
  return {source:asm.join("\n")+"\n",origin};
};
if(typeof module!=="undefined") module.exports=compileRelay;
