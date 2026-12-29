// Refresh committed data in place across tabs and application workers.
(() => {
    if(window.LiveUpdates)return;
    const originalFetch=window.fetch.bind(window);
    let seen=Number(document.querySelector('meta[name="portal-revision"]')?.content || 0);
    let refreshing=false,queued=false,timer,requestSequence=0,chatSignature='';
    const dirty=new Set();
    const preserve='.chat-workspace,.calendar-board,.calendar-aside,.ql-container,.ql-toolbar,[data-live-preserve],canvas,script,style';
    const key=node=>node.nodeType===1?(node.id?'id:'+node.id:
        ['data-topic-id','data-batch-card','data-round-id','data-user-id','data-group-id','data-mentor-id'].map(name=>node.hasAttribute(name)?name+':'+node.getAttribute(name):'').find(Boolean) || ''):'';
    function patch(current,next){
        if(current.nodeType!==next.nodeType || current.nodeName!==next.nodeName){current.replaceWith(document.importNode(next,true));return;}
        if(current.nodeType===3){if(current.nodeValue!==next.nodeValue)current.nodeValue=next.nodeValue;return;}
        if(current.nodeType!==1 || current.matches(preserve))return;
        const expanded=current.matches('[data-bs-toggle="collapse"],[data-bs-toggle="dropdown"]')?current.getAttribute('aria-expanded'):null;
        const states=current.matches('.collapse,.tab-pane,.dropdown-menu,[id^="view-"],details')?{
            show:current.classList.contains('show'),active:current.classList.contains('active'),hidden:current.classList.contains('hidden'),open:current.open}:null;
        const control=current.matches('input,textarea,select')?{value:current.value,checked:current.checked}:null;
        for(const attr of [...current.attributes])if(!next.hasAttribute(attr.name)&&!attr.name.startsWith('data-live-'))current.removeAttribute(attr.name);
        for(const attr of next.attributes)if(current.getAttribute(attr.name)!==attr.value)current.setAttribute(attr.name,attr.value);
        if(states){for(const name of ['show','active','hidden'])current.classList.toggle(name,states[name]);if(current.tagName==='DETAILS')current.open=states.open;}
        if(expanded!==null){current.setAttribute('aria-expanded',expanded);if(current.matches('[data-bs-toggle="collapse"]'))current.classList.toggle('collapsed',expanded!=='true');}
        const old=[...current.childNodes],used=new Set();let pointer=current.firstChild;
        for(let index=0;index<next.childNodes.length;index++){
            const incoming=next.childNodes[index],identity=key(incoming);
            let match=identity?old.find(node=>!used.has(node)&&key(node)===identity):old[index];
            if(!match || used.has(match) || (!identity && key(match)) || match.nodeType!==incoming.nodeType || match.nodeName!==incoming.nodeName){
                match=document.importNode(incoming,true);current.insertBefore(match,pointer);
            }else{
                used.add(match);if(match!==pointer)current.insertBefore(match,pointer);patch(match,incoming);
            }
            pointer=match.nextSibling;
        }
        for(const child of old)if(!used.has(child)&&child.parentNode===current)child.remove();
        if(control){
            if(current.tagName!=='SELECT'||[...current.options].some(option=>option.value===control.value))current.value=control.value;
            if('checked' in current)current.checked=control.checked;
        }
    }
    function busy(scope){
        for(const form of [...dirty])if(!form.isConnected)dirty.delete(form);
        return !!document.querySelector('.modal.show,dialog[open]') || !!window.Swal?.isVisible?.() || [...dirty].some(form=>!scope||scope.contains(form));
    }
    function schedule(delay=200){queued=true;clearTimeout(timer);timer=setTimeout(()=>{timer=null;refresh();},delay);}
    async function refresh(options={}){
        queued=true;if(refreshing || document.hidden)return;
        refreshing=true;queued=false;
        const sequence=++requestSequence;
        try{
            const student=location.pathname.startsWith('/student');
            if(student){
                const visible=[...document.querySelectorAll('[id^="view-s-"]')].find(view=>!view.classList.contains('hidden'));
                if(visible&&['view-s-mentors','view-s-explore','view-s-profile'].includes(visible.id)){
                    if(busy(visible)){schedule(800);return;}
                    const url=location.pathname+location.search;
                    const response=await originalFetch(url,{cache:'no-store'});
                    if(response.ok&&url===location.pathname+location.search){
                        const page=new DOMParser().parseFromString(await response.text(),'text/html'),next=page.getElementById(visible.id);
                        if(next&&!busy(visible)){
                            patch(visible,next);
                            if(visible.id==='view-s-mentors')window.filterStudentMentors?.();
                            document.dispatchEvent(new CustomEvent('portal:updated'));
                        }
                    }
                }
                await window.checkAndLoadMyTopic?.();
                if(!document.getElementById('view-s-group')?.classList.contains('hidden'))await window.refreshStudentGroupView?.();
                await window.refreshMentorDirectoryLoads?.(true);
                if(!document.getElementById('view-s-submit')?.classList.contains('hidden'))await window.loadSubmissionsData?.();
                if(!document.getElementById('view-s-templates')?.classList.contains('hidden'))await window.refreshTemplateList?.();
                if(!document.getElementById('view-s-members')?.classList.contains('hidden'))await window.filterStudentMembers?.();
            }else{
                const current=document.querySelector('[data-live-page]');
                if(current&&busy(current)){schedule(800);return;}
                if(window.FacultyStudentDirectory)await window.FacultyStudentDirectory.refresh();
                else if(window.ReportRoundsWorkspace)await window.ReportRoundsWorkspace.refresh();
                else if(current && !current.querySelector('.chat-workspace,.calendar-page')&&!location.pathname.includes('/analysis')){
                    if(busy()){schedule(800);return;}
                    const url=location.pathname+location.search;
                    const response=await originalFetch(url,{cache:'no-store',headers:{'X-Requested-With':'XMLHttpRequest'}});
                    if(!response.ok){if(response.status>=500 || response.status===429)schedule(2500);return;}
                    if(new URL(response.url,location.href).pathname!==location.pathname)return;
                    const page=new DOMParser().parseFromString(await response.text(),'text/html');
                    const next=page.querySelector('[data-live-page]');
                    if(next && sequence===requestSequence && url===location.pathname+location.search && !busy()){
                        const x=scrollX,y=scrollY;
                        patch(current,next);window.bindDynamicPortalControls?.();
                        for(const selector of ['.top-bar','.sidebar-menu-wrapper']){
                            const old=document.querySelector(selector),updated=page.querySelector(selector);
                            if(old&&updated)patch(old,updated);
                        }
                        document.dispatchEvent(new CustomEvent('portal:updated'));
                        window.onLecFilterChange?.();
                        window.initLecturerProgress?.();scrollTo(x,y);
                    }else if(next)schedule(800);
                }
            }
            const element=document.getElementById('studentCalendar')||document.getElementById('calendar');
            if(element&&!element.closest('.hidden'))await window.CalendarWorkspace?.init(element.id);
            const chat=document.querySelector('.chat-workspace');
            if(chat&&!chat.closest('.hidden')){
                if(window.activeChatId)await window.fetchChatMessages?.(true);
                if(document.getElementById('chat-sidebar')?.classList.contains('active'))await window.fetchChatMembers?.();
            }
            window.syncNotificationsLive?.(true);
            document.dispatchEvent(new CustomEvent('portal:data-updated'));
        }catch(error){schedule(2500);}
        finally{refreshing=false;if(queued&&!timer)schedule(800);}
    }
    window.fetch=async function(input,init){
        const sourceForm=document.activeElement?.closest?.('form');
        const response=await originalFetch(input,init);
        const method=String(init?.method || (input instanceof Request?input.method:'GET')).toUpperCase();
        const url=new URL(input instanceof Request?input.url:String(input),location.href);
        if(response.ok&&!['GET','HEAD','OPTIONS'].includes(method)&&url.origin===location.origin&&url.pathname.startsWith('/api/')&&!/^\/api\/(?:chat|notifications|auth|analysis)(?:\/|$)/.test(url.pathname)){
            if(sourceForm)dirty.delete(sourceForm);
            schedule();document.dispatchEvent(new CustomEvent('portal:mutation',{detail:{path:url.pathname,method}}));
        }
        return response;
    };
    document.addEventListener('input',event=>{
        const field=event.target,form=field.closest?.('form');
        if(form && !field.matches('input[type="search"]') && !/search|filter/i.test(field.id||''))dirty.add(form);
    });
    document.addEventListener('hidden.bs.modal',event=>{event.target.querySelectorAll('form').forEach(form=>dirty.delete(form));if(queued)schedule(0);});
    document.addEventListener('reset',event=>{dirty.delete(event.target);if(queued)schedule(0);});
    document.addEventListener('close',event=>{event.target.querySelectorAll?.('form').forEach(form=>dirty.delete(form));if(queued)schedule(0);},true);
    document.addEventListener('visibilitychange',()=>{if(!document.hidden){window.syncNotificationsLive?.(true);if(queued)schedule(0);}});
    window.addEventListener('focus',()=>window.syncNotificationsLive?.(true));
    function afterMutation(){
        document.querySelectorAll('.modal.show').forEach(modal=>{
            modal.querySelectorAll('form').forEach(form=>dirty.delete(form));
            const instance=window.bootstrap?.Modal.getInstance(modal);
            if(instance){
                const close=()=>instance.hide();
                modal.addEventListener('shown.bs.modal',close,{once:true});
                modal.addEventListener('hidden.bs.modal',()=>modal.removeEventListener('shown.bs.modal',close),{once:true});
                close();
            }
        });
        const form=document.activeElement?.closest?.('form');if(form)dirty.delete(form);
        return refresh({force:true});
    }
    window.LiveUpdates={refresh,afterMutation,acceptState(data){
        const signature=JSON.stringify([data.chat_unread_count,data.private_chat_revision]);
        const chat=document.querySelector('.chat-workspace');
        if(chat&&!chat.closest('.hidden')&&signature!==chatSignature){chatSignature=signature;window.fetchPrivateConversations?.();}
        if(typeof data.portal_revision!=='number')return;
        if(data.portal_revision!==seen){seen=data.portal_revision;schedule();}
    },patch};
})();
