(function(){
    'use strict';
    const search=document.getElementById('facultyStudentSearch'),list=document.getElementById('facultyStudentList');
    if(!search || !list)return;
    let controller,timer;
    async function load(page=1){
        controller?.abort();controller=new AbortController();list.setAttribute('aria-busy','true');
        try{
            const params=new URLSearchParams({q:search.value,page,fragment:'1'});
            const response=await fetch('/faculty/students?'+params,{signal:controller.signal});
            const data=await response.json();if(!response.ok)throw Error(data.error || 'Không tải được danh sách.');
            list.innerHTML=data.html;
        }catch(error){if(error.name!=='AbortError')window.showToast?.(error.message,'error');}
        finally{list.removeAttribute('aria-busy');}
    }
    search.addEventListener('input',()=>{clearTimeout(timer);timer=setTimeout(()=>load(1),220);});
    list.addEventListener('click',event=>{const button=event.target.closest('[data-student-page]');if(button&&!button.disabled)load(Number(button.dataset.studentPage));});
    const file=document.getElementById('studentImportFile'),preview=document.getElementById('previewStudentImport'),confirm=document.getElementById('confirmStudentImport');
    const status=document.getElementById('studentImportFeedback'),table=document.getElementById('studentImportPreview');
    let checkedFile=null;
    file.addEventListener('change',()=>{checkedFile=null;confirm.disabled=true;table.replaceChildren();status.textContent='';});
    async function submit(commit){
        if(!file.files[0]){status.textContent='Chọn tệp CSV hoặc XLSX.';return;}
        if(commit && checkedFile!==file.files[0])return;
        const form=new FormData();form.append('file',file.files[0]);if(commit)form.append('confirm','1');
        preview.disabled=true;confirm.disabled=true;status.textContent=commit?'Đang tạo tài khoản...':'Đang kiểm tra dữ liệu...';
        try{
            const response=await fetch('/api/accounts/import-students',{method:'POST',body:form});
            const data=await response.json();if(!response.ok)throw Error((data.errors || [data.error || 'Không nhập được dữ liệu.']).join('\n'));
            if(commit){
                checkedFile=null;status.textContent=data.message;table.replaceChildren();
                const download=document.createElement('button');download.className='btn btn-outline-primary mt-2';download.textContent='Tải thông tin đăng nhập';
                download.onclick=()=>{const cell=value=>'"'+String(value ?? '').replace(/^[=+@-]/,"'$&").replace(/"/g,'""')+'"';const csv='\uFEFF'+[['Tài khoản','Họ tên','Mật khẩu'],...data.credentials.map(row=>[row.username,row.full_name,row.password])].map(row=>row.map(cell).join(',')).join('\r\n');const url=URL.createObjectURL(new Blob([csv],{type:'text/csv;charset=utf-8'}));const link=document.createElement('a');link.href=url;link.download='tai-khoan-sinh-vien.csv';link.click();setTimeout(()=>URL.revokeObjectURL(url),1000);};
                table.append(download);await load(1);
            }else{
                checkedFile=file.files[0];confirm.disabled=false;status.textContent=`${data.count} sinh viên hợp lệ. Chỉ tạo tài khoản sau khi bạn xác nhận.`;
                table.innerHTML='<table class="table table-sm"><thead><tr><th>MSSV</th><th>Họ tên</th><th>Email</th></tr></thead><tbody>'+data.rows.map(row=>`<tr><td>${window.uiText(row.student_id)}</td><td>${window.uiText(row.full_name)}</td><td>${window.uiText(row.email)}</td></tr>`).join('')+'</tbody></table>';
            }
        }catch(error){checkedFile=null;status.textContent=error.message;}
        finally{preview.disabled=false;}
    }
    preview.addEventListener('click',()=>submit(false));confirm.addEventListener('click',()=>submit(true));
})();
