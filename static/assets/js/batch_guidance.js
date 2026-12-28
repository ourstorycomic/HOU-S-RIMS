(function(){
    'use strict';
    const MAX_FILE=25*1024*1024,MAX_TOTAL=45*1024*1024,cache=new WeakMap(),busy=new Set();
    const status=(prefix,message,error=false)=>{
        const node=document.getElementById(prefix+'UploadStatus') || document.getElementById(prefix+'BatchUploadStatus');if(!node)return;
        node.textContent=message;node.classList.toggle('text-danger',error);node.classList.toggle('text-muted',!error);
        node.setAttribute('role',error?'alert':'status');
    };
    async function responseData(response){
        const raw=await response.text();let data;
        try{data=JSON.parse(raw);}catch(error){data=null;}
        if(response.status===413)throw Error('Tài liệu vượt giới hạn tiếp nhận. Vui lòng tải lại; nếu vẫn lỗi, chọn tệp nhỏ hơn 25 MB.');
        if(!response.ok)throw Error(data?.error || data?.message || (response.status===401?'Phiên đăng nhập đã hết hạn. Vui lòng đăng nhập lại.':response.status===403?'Bạn không có quyền thực hiện thao tác này.':'Máy chủ chưa xử lý được yêu cầu (HTTP '+response.status+'). Vui lòng thử lại.'));
        if(!data)throw Error('Máy chủ trả về dữ liệu không hợp lệ. Vui lòng thử lại.');
        return data;
    }
    async function attach(form,fileInput,prefix,options={}){
        const purpose=options.purpose || 'batch',maxFiles=purpose==='report_round'?8:5,maxFile=purpose==='report_round'?20*1024*1024:MAX_FILE;
        const extensions=purpose==='report_round'?/\.(pdf|doc|docx|xlsx|pptx|zip)$/i:/\.(pdf|docx|xlsx|pptx)$/i;
        const files=Array.from(fileInput?.files || []);
        if(files.length>maxFiles)throw Error(`Mỗi lần được đính kèm tối đa ${maxFiles} tài liệu.`);
        if(files.reduce((sum,file)=>sum+file.size,0)>MAX_TOTAL)throw Error('Tổng văn bản hướng dẫn tối đa 45 MB.');
        for(const file of files){
            if(!extensions.test(file.name))throw Error(purpose==='report_round'?'Chỉ hỗ trợ PDF, DOC, DOCX, XLSX, PPTX hoặc ZIP.':'Chỉ hỗ trợ PDF, DOCX, XLSX hoặc PPTX.');
            if(!file.size || file.size>maxFile)throw Error(`Tệp ${file.name} phải có dung lượng từ 1 byte đến ${maxFile/(1024*1024)} MB.`);
        }
        const tickets=[];
        for(let index=0;index<files.length;index++){
            const file=files[index],saved=cache.get(file);
            if(saved && saved.purpose===purpose && Date.now()-saved.at<100*60*1000){tickets.push(saved.ticket);continue;}
            status(prefix,`Đang tải tài liệu ${index+1}/${files.length}: ${file.name}`);
            const bytes=await file.arrayBuffer(),digest=await crypto.subtle.digest('SHA-256',bytes);
            const sha256=Array.from(new Uint8Array(digest),byte=>byte.toString(16).padStart(2,'0')).join('');
            const lease=await responseData(await fetch('/api/batches/guidance-uploads',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({name:file.name,size:file.size,sha256,purpose})}));
            const uploadUrl=new URL(lease.upload_url,location.origin);
            if(uploadUrl.origin!==location.origin && (uploadUrl.protocol!=='https:' || !uploadUrl.hostname.endsWith('.supabase.co')))throw Error('Đường dẫn tải tài liệu không hợp lệ.');
            // Only this object's upload signature is sent. Account cookies stay on our origin.
            const uploaded=await fetch(uploadUrl.href,{method:'PUT',body:file,credentials:uploadUrl.origin===location.origin?'same-origin':'omit',headers:{'Content-Type':file.type || 'application/octet-stream'}});
            await responseData(uploaded);cache.set(file,{ticket:lease.ticket,at:Date.now(),purpose});tickets.push(lease.ticket);
        }
        if(tickets.length)form.append('guidance_uploads',JSON.stringify(tickets));
        status(prefix,'Đang kiểm tra tài liệu và lưu thông tin đợt...');
    }
    function setBusy(prefix,value){
        const modal=document.getElementById(prefix==='create'?'modalCreateBatch':'modalEditBatch');
        if(value)busy.add(prefix);else busy.delete(prefix);
        modal?.querySelectorAll('[data-batch-submit], [data-bs-dismiss="modal"]').forEach(button=>{button.disabled=value;});
        const submit=modal?.querySelector('[data-batch-submit]');if(submit){submit.textContent=value?'Đang xử lý...':submit.dataset.batchSubmit;}
    }
    window.BatchGuidance={attach,responseData,isBusy:prefix=>busy.has(prefix),setBusy,
        async uploadFiles(files,prefix,options){const form=new FormData();await attach(form,{files},prefix,options);return JSON.parse(form.get('guidance_uploads') || '[]');},
        dispatchMail:()=>fetch('/api/notifications/delivery-status',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({dispatch_only:true}),keepalive:true}).catch(()=>{}),
        fail:(prefix,error)=>{
            const message=/failed to fetch|networkerror|load failed/i.test(error.message || '')
                ? 'Chưa tải được tài liệu. Kiểm tra kết nối mạng và thử lại.'
                : error.message || 'Không kết nối được tới máy chủ. Vui lòng thử lại.';
            status(prefix,message,true);
            document.getElementById(prefix+'BatchUploadStatus')?.scrollIntoView({block:'nearest'});
        }};
    for(const prefix of ['create','edit']){
        const modal=document.getElementById(prefix==='create'?'modalCreateBatch':'modalEditBatch');
        modal?.addEventListener('hide.bs.modal',event=>{if(busy.has(prefix))event.preventDefault();});
        document.getElementById(prefix+'BatchDoc')?.addEventListener('change',()=>status(prefix,''));
        modal?.addEventListener('hidden.bs.modal',()=>{
            status(prefix,'');
            for(const file of Array.from(document.getElementById(prefix+'BatchDoc')?.files || [])){
                const entry=cache.get(file);if(!entry)continue;cache.delete(file);
                fetch('/api/batches/guidance-uploads',{method:'DELETE',headers:{'Content-Type':'application/json'},body:JSON.stringify({ticket:entry.ticket})}).catch(()=>{});
            }
        });
    }
})();
