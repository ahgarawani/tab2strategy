"""Tabbed TUI driven by the same argparse actions as the CLI; standard library only."""
import os
import textwrap

from .interface_catalog import catalog,PAGES


def move(key,page,row,counts,keys):
    if key in (27,ord('q'),ord('Q')):return page,row,'exit'
    if key in (keys.KEY_RIGHT,9):return (page+1)%len(counts),0,'move'
    if key in (keys.KEY_LEFT,getattr(keys,'KEY_BTAB',353)):return (page-1)%len(counts),0,'move'
    if key==getattr(keys,'KEY_F1',265):return len(counts)-1,0,'move'
    count=max(1,counts[page])
    if key in (keys.KEY_UP,ord('k')):row=(row-1)%count
    elif key in (keys.KEY_DOWN,ord('j')):row=(row+1)%count
    elif key==keys.KEY_HOME:row=0
    elif key==keys.KEY_END:row=count-1
    elif key in (10,13,keys.KEY_ENTER):return page,row,'select'
    return page,row,'move'


def put(screen,y,x,text,style=0):
    import curses
    h,w=screen.getmaxyx()
    if y<0 or y>=h or x>=w:return
    try:screen.addnstr(y,x,str(text),max(0,w-x-1),style)
    except curses.error:pass


def edit_text(screen,terminal,label,value):
    value=str(value or '');cursor=len(value)
    try:terminal.curs_set(1)
    except terminal.error:pass
    try:
        while True:
            h,w=screen.getmaxyx();screen.erase()
            put(screen,1,2,label,terminal.A_BOLD)
            put(screen,3,2,'Enter: accept   Esc: cancel   Backspace/Delete: edit')
            offset=max(0,cursor-max(10,w-8));visible=value[offset:offset+max(1,w-5)]
            put(screen,5,2,visible)
            try:screen.move(5,min(w-2,2+cursor-offset))
            except terminal.error:pass
            screen.refresh();key=screen.get_wch()
            if key in ('\n','\r',terminal.KEY_ENTER):return value.strip()
            if key in ('\x1b',):return None
            if key in (terminal.KEY_BACKSPACE,'\b','\x7f'):
                if cursor:value=value[:cursor-1]+value[cursor:];cursor-=1
            elif key==terminal.KEY_DC:value=value[:cursor]+value[cursor+1:]
            elif key==terminal.KEY_LEFT:cursor=max(0,cursor-1)
            elif key==terminal.KEY_RIGHT:cursor=min(len(value),cursor+1)
            elif key==terminal.KEY_HOME:cursor=0
            elif key==terminal.KEY_END:cursor=len(value)
            elif key=='\x15':value='';cursor=0
            elif key=='\x03':raise KeyboardInterrupt
            elif isinstance(key,str) and key.isprintable():value=value[:cursor]+key+value[cursor:];cursor+=len(key)
    finally:
        try:terminal.curs_set(0)
        except terminal.error:pass


def form(screen,terminal,action,parser,preferences=None,saved_values=None):
    from .pipeline import PipelineError
    values=saved_values if saved_values is not None else action.defaults()
    if not values:values.update(action.defaults());values.update(preferences or {})
    elif saved_values is None:values.update(preferences or {})
    selected=0;error=''
    while True:
        h,w=screen.getmaxyx()
        if h<12 or w<45:return None
        screen.erase();put(screen,1,2,action.label+' | ./migrate '+action.command,terminal.A_BOLD)
        put(screen,2,2,action.effect)
        put(screen,3,2,'Up/Down: field | Enter: edit | F5: execute | F6: CLI preview | Esc: back')
        size=max(1,h-11);top=max(0,selected-size+1)
        for i,field in enumerate(action.fields[top:top+size],top):
            value=values[field.key]
            rendered=('Yes' if value else 'No') if field.boolean else str(value) if value not in ('',None) else '(not set)'
            put(screen,5+i-top,2,('> ' if i==selected else '  ')+field.label+' = '+rendered,
                terminal.A_REVERSE if i==selected else 0)
        field=action.fields[selected]
        for n,line in enumerate(textwrap.wrap(field.description,max(20,w-5))[:2]):put(screen,h-5+n,2,line)
        put(screen,h-3,2,action.equivalent(values))
        put(screen,h-2,2,error or '* Required field. Choices: Left/Right. Output options are shared CLI flags.')
        screen.refresh();key=screen.getch()
        if key==27:return None
        if key==getattr(terminal,'KEY_F6',270):
            definition(screen,terminal,{'title':action.label,'section':'command preview',
                'description':action.equivalent(values),'command':'F5 on the form executes this command.'})
            continue
        if key==getattr(terminal,'KEY_F5',269):
            try:argv=action.arguments(values);parser.parse_args(argv)
            except ValueError as ex:error=str(ex);continue
            return argv
        if key==terminal.KEY_UP:selected=(selected-1)%len(action.fields)
        elif key in (terminal.KEY_DOWN,9):selected=(selected+1)%len(action.fields)
        elif key in (10,13,terminal.KEY_ENTER,terminal.KEY_LEFT,terminal.KEY_RIGHT,32):
            field=action.fields[selected];choices=list(field.action.choices or [])
            if choices and not field.required and field.default in ('',None):choices.insert(0,'')
            if field.boolean:values[field.key]=not values[field.key]
            elif choices:
                old=choices.index(values[field.key]) if values[field.key] in choices else -1
                step=-1 if key==terminal.KEY_LEFT else 1
                values[field.key]=choices[(old+step)%len(choices)]
            elif key in (10,13,terminal.KEY_ENTER):
                value=edit_text(screen,terminal,field.label,values[field.key])
                if value is not None:values[field.key]=value
            action.clear_exclusive_peers(values,field);error=''


def definition(screen,terminal,entry):
    scroll=0
    while True:
        h,w=screen.getmaxyx();screen.erase()
        lines=[entry['title'],'',*textwrap.wrap(entry['description'],max(20,w-5)),
               '', entry.get('command') or './migrate glossary '+entry['key']]
        size=max(1,h-5);scroll=min(scroll,max(0,len(lines)-size))
        put(screen,1,2,('Learn | ' if entry['section'] in ('terms','states') else '')+entry['section'],terminal.A_BOLD)
        for i,line in enumerate(lines[scroll:scroll+size]):put(screen,3+i,2,line)
        put(screen,h-1,2,'Up/Down: scroll   Enter/Esc: back')
        screen.refresh();key=screen.getch()
        if key in (27,10,13,terminal.KEY_ENTER):return
        if key==terminal.KEY_UP:scroll=max(0,scroll-1)
        elif key==terminal.KEY_DOWN:scroll+=1


def rows_for_page(actions,definitions,page,search=''):
    rows=[('action',a) for a in actions if a.page==page]
    if page=='Learn':
        rows += [('definition',d) for d in definitions if not search or search.casefold() in
                 (' '.join(str(v) for v in d.values())).casefold()]
    return rows


def choose(screen,terminal,parser,actions,definitions,state,color=True):
    try:terminal.curs_set(0)
    except terminal.error:pass
    screen.keypad(True)
    title_style=terminal.A_BOLD
    if color and terminal.has_colors():
        terminal.start_color();terminal.init_pair(1,terminal.COLOR_CYAN,terminal.COLOR_BLACK)
        title_style|=terminal.color_pair(1)
    while True:
        h,w=screen.getmaxyx()
        if h<15 or w<55:return None
        page=state['page'];items=rows_for_page(actions,definitions,PAGES[page],state.get('search',''))
        state['row']=min(state['row'],max(0,len(items)-1));row=state['row'];screen.erase()
        put(screen,0,2,'Tableau -> Strategy | Migration control',title_style)
        # Show a sliding horizontal tab strip if the terminal is narrow.
        labels=[' '+p+' ' for p in PAGES];start=0
        while sum(len(s)+1 for s in labels[start:page+1])>w-5:start+=1
        x=2
        for i in range(start,len(PAGES)):
            if x+len(labels[i])>w-1:break
            put(screen,2,x,labels[i],terminal.A_REVERSE|terminal.A_BOLD if i==page else terminal.A_BOLD)
            x+=len(labels[i])+1
        put(screen,4,2,'Left/Right or Tab: page | Up/Down: select | Enter: open | Esc/q: exit')
        size=max(1,h-10);top=max(0,row-size+1)
        for i,(kind,item) in enumerate(items[top:top+size],top):
            label=item.label if kind=='action' else ('State: ' if item['section']=='states' else '')+item['title']
            put(screen,6+i-top,2,('> ' if i==row else '  ')+label,terminal.A_REVERSE if i==row else 0)
        if items:
            kind,item=items[row]
            detail=item.effect if kind=='action' else item['description']
            put(screen,h-3,2,detail)
            put(screen,h-2,2,'CLI: ./migrate '+item.command+' --help' if kind=='action' else './migrate glossary '+item['key'])
        put(screen,h-1,2,'F1: Learn | /: search Learn | All actions use the same CLI handlers and arguments.')
        screen.refresh();key=screen.getch()
        if PAGES[page]=='Learn' and key==ord('/'):
            query=edit_text(screen,terminal,'Search terminology / states (blank clears)',state.get('search',''))
            if query is not None:state.update(search=query,row=0)
            continue
        counts=[max(1,len(rows_for_page(actions,definitions,p,state.get('search','')))) for p in PAGES]
        page,row,event=move(key,page,row,counts,terminal);state.update(page=page,row=row)
        if event=='exit':return []
        if event=='select' and items:
            kind,item=items[row]
            if kind=='definition':definition(screen,terminal,item)
            else:
                saved=state.setdefault('forms',{}).setdefault(item.command,{})
                argv=form(screen,terminal,item,parser,state.get('preferences'),saved)
                if argv is not None:return argv


def numbered(parser,actions,definitions,dispatch,preferences=None):
    """All commands/flags remain reachable when a terminal cannot run curses."""
    page=0
    while True:
        print('\n'+' | '.join(f'{i+1}:{name}' for i,name in enumerate(PAGES)))
        print('Page: '+PAGES[page])
        rows=rows_for_page(actions,definitions,PAGES[page])
        for i,(kind,item) in enumerate(rows,1):print(f'{i}. '+(item.label if kind=='action' else item['title']))
        value=input('Action number, pN to change page, q to exit > ').strip()
        if value.lower()=='q':return 0
        if value.startswith('p') and value[1:].isdigit():page=(int(value[1:])-1)%len(PAGES);continue
        if not value.isdigit() or not 1<=int(value)<=len(rows):continue
        kind,item=rows[int(value)-1]
        if kind=='definition':dispatch(['glossary',item['key']])
        else:
            values=item.defaults();values.update(preferences or {})
            for field in item.fields:
                value=input(f'{field.label} [{values[field.key]}]'+(' (y/n)' if field.boolean else '')+' > ').strip()
                if value:
                    values[field.key]=value.lower() in ('y','yes','1','true') if field.boolean else value
                    item.clear_exclusive_peers(values,field)
            from .pipeline import PipelineError
            try:argv=item.arguments(values);parser.parse_args(argv)
            except ValueError as error:print(str(error));continue
            print(item.equivalent(values))
            # Entering execution is explicit, like pressing F5 in the tabbed form.
            execute=input('Enter to execute, b to return > ').strip()
            if execute.lower()!='b':dispatch(argv)
        input('Enter to return to pages > ')


def launch(parser,states,dispatch,console):
    from .glossary import entries
    actions=catalog(parser);definitions=entries(states)
    preferences={'color':'always' if console.color else 'never'}
    if os.environ.get('TERM','dumb')=='dumb':return numbered(parser,actions,definitions,dispatch,preferences)
    try:import curses
    except ImportError:return numbered(parser,actions,definitions,dispatch,preferences)
    state={'page':0,'row':0,'search':'','preferences':preferences}
    while True:
        try:
            if hasattr(curses,'set_escdelay'):curses.set_escdelay(100)
            argv=curses.wrapper(lambda screen:choose(screen,curses,parser,actions,definitions,state,console.color))
        except curses.error:return numbered(parser,actions,definitions,dispatch,preferences)
        if argv is None:return numbered(parser,actions,definitions,dispatch,preferences)
        if not argv:return 0
        # wrapper restores the normal terminal before CLI execution, so progress,
        # JSON, paging and interruption use exactly the existing CLI semantics.
        import shlex
        console.say('\nCommand: '+shlex.join(['./migrate',*argv]),'title')
        code=dispatch(argv)
        console.say('Command completed.' if code==0 else f'Command stopped (exit {code}); inspect the message above.',
                    'good' if code==0 else 'warning')
        try:input('\nPress Enter to return to '+PAGES[state['page']]+'...')
        except EOFError:return 0
