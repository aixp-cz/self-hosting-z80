def run(code, data):
    m=bytearray(16384); stack=[]; ret=[]; pc=0; output=bytearray(); inp=iter(data+b'\0'); steps=0
    def pop():
        if not stack: raise RuntimeError(f'underflow pc={pc-1} ret={ret[-8:]}')
        return stack.pop()
    while True:
        steps+=1
        if steps>100000000: raise RuntimeError('step limit')
        op=code[pc]; pc+=1
        if op==0:
            if not ret: return bytes(output)
            pc=ret.pop()
        elif op in (1,2,3,4):
            v=code[pc]+256*code[pc+1];pc+=2
            if op==1: stack.append(v)
            if op==2: pc=v
            if op==3 and pop()==0: pc=v
            if op==4: ret.append(pc);pc=v
        elif op==5: stack.append(stack[-1])
        elif op==6: pop()
        elif op==7: stack[-2:]=stack[-2:][::-1]
        elif op==8: stack.append(stack[-2])
        elif 9<=op<=16:
            b=pop();a=pop(); stack.append(([lambda:a+b,lambda:a-b,lambda:a*b,lambda:int(a==b),lambda:int(a<b),lambda:a&b,lambda:a|b,lambda:a^b][op-9]())&65535)
        elif op==17: stack.append(m[pop()])
        elif op==18: a=pop();m[a]=pop()&255
        elif op==19: a=pop();stack.append(m[a]+256*m[a+1])
        elif op==20: a=pop();v=pop();m[a]=v&255;m[a+1]=v>>8
        elif op==21: stack.append(next(inp))
        elif op==22: output.append(pop()&255)
        elif op==23: raise RuntimeError('guest abort pc='+str(pc-1))
        else: raise RuntimeError('opcode '+str(op))


