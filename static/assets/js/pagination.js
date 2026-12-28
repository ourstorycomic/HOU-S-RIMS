/* Shared pagination for directories and lists already present in the page. */
(() => {
    function render(host,{page=1,pages=1,total=0,perPage=12,onPage}) {
        if(!host)return;
        host.replaceChildren();host.classList.add('portal-pagination');
        host.setAttribute('aria-label','Phân trang');
        const summary=document.createElement('span');summary.className='pagination-summary';
        summary.textContent=total?`${(page-1)*perPage+1}–${Math.min(page*perPage,total)} / ${total}`:'Không có kết quả';
        host.append(summary);
        if(pages<=1)return;
        const controls=document.createElement('div');controls.className='pagination-controls';
        function button(label,target,disabled=false,current=false,ariaLabel=''){
            const node=document.createElement('button');node.type='button';node.textContent=label;
            node.disabled=disabled;node.className='pagination-button';
            if(current)node.setAttribute('aria-current','page');
            node.setAttribute('aria-label',ariaLabel||`Trang ${target}`);
            node.onclick=()=>onPage(target);controls.append(node);
        }
        button('‹',page-1,page<=1,false,'Trang trước');
        const visible=new Set([1,pages,page-1,page,page+1]);let previous=0;
        for(const number of [...visible].filter(n=>n>=1&&n<=pages).sort((a,b)=>a-b)){
            if(previous && number>previous+1){const dots=document.createElement('span');dots.textContent='…';controls.append(dots);}
            button(String(number),number,false,number===page);previous=number;
        }
        button('›',page+1,page>=pages,false,'Trang sau');host.append(controls);
    }
    function mount(container=document){
        container.querySelectorAll('[data-portal-pagination]').forEach(host=>render(host,{
            page:Number(host.dataset.page),pages:Number(host.dataset.pages),total:Number(host.dataset.total),perPage:Number(host.dataset.perPage)||12,
            onPage:page=>{
                if(host.dataset.queryParam){const url=new URL(location.href);url.searchParams.set(host.dataset.queryParam,page);location.assign(url);}
                else host.dispatchEvent(new CustomEvent('portal-page',{bubbles:true,detail:{page}}));
            }
        }));
    }
    const states=new WeakMap();
    function elements(container,selector,perPage=12,reset=false){
        if(!container)return;
        let state=states.get(container);
        if(!state){const nav=document.createElement('nav');container.after(nav);state={page:1,nav};states.set(container,state);}
        if(reset)state.page=1;
        const all=[...container.querySelectorAll(selector)];
        const items=all.filter(node=>!node.hidden&&!node.classList.contains('d-none')&&node.style.display!=='none');
        const pages=Math.max(1,Math.ceil(items.length/perPage));state.page=Math.min(pages,state.page);
        all.forEach(node=>node.removeAttribute('data-page-hidden'));
        items.forEach((node,index)=>node.dataset.pageHidden=String(index<(state.page-1)*perPage||index>=state.page*perPage));
        render(state.nav,{page:state.page,pages,total:items.length,perPage,onPage:page=>{state.page=page;elements(container,selector,perPage);container.scrollTop=0;}});
    }
    function init(){
        mount();
        const mentors=document.getElementById('studentMentorsContainer');
        if(mentors){
            elements(mentors,'.mentor-item');let timer;
            new MutationObserver(()=>{clearTimeout(timer);timer=setTimeout(()=>elements(mentors,'.mentor-item',12,true),0);}).observe(mentors,{subtree:true,attributes:true,attributeFilter:['class','style'],childList:true});
        }
        document.querySelectorAll('.table-responsive table').forEach(table=>{
            if(table.closest('.calendar-page') || !table.tBodies[0] || table.tBodies[0].rows.length<=12)return;
            const body=table.tBodies[0];let timer;
            elements(table,'tbody > tr');
            new MutationObserver(()=>{clearTimeout(timer);timer=setTimeout(()=>elements(table,'tbody > tr',12,true),0);}).observe(body,{subtree:true,childList:true,attributes:true,attributeFilter:['style','class','hidden']});
        });
    }
    window.PortalPagination={render,elements,mount};document.addEventListener('DOMContentLoaded',init);
})();
