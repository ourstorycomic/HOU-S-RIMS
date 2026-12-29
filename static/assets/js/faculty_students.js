(function(){
    'use strict';
    const search=document.getElementById('facultyStudentSearch'),list=document.getElementById('facultyStudentList');
    if(!search || !list)return;
    const major=document.getElementById('facultyStudentMajor');
    let controller,timer,currentPage=1,editorVersion=0;
    async function load(page=currentPage){
        controller?.abort();const active=new AbortController();controller=active;list.setAttribute('aria-busy','true');
        try{
            const params=new URLSearchParams({q:search.value,major:major.value,page,fragment:'1'});
            const response=await fetch('/faculty/students?'+params,{signal:active.signal});
            const data=await response.json();if(!response.ok)throw Error(data.error || 'Không tải được danh sách.');
            if(controller!==active)return;
            list.innerHTML=data.html;currentPage=data.page;window.PortalPagination?.mount(list);
        }catch(error){if(error.name!=='AbortError')window.showToast?.(error.message,'error');}
        finally{if(controller===active)list.removeAttribute('aria-busy');}
    }
    window.FacultyStudentDirectory={refresh:()=>load()};
    search.addEventListener('input',()=>{clearTimeout(timer);timer=setTimeout(()=>load(1),220);});
    list.addEventListener('portal-page',event=>load(event.detail.page));
    major.addEventListener('change',()=>load(1));
    const form=document.getElementById('studentEditor'),feedback=document.getElementById('studentEditorFeedback');
    const modal=bootstrap.Modal.getOrCreateInstance(document.getElementById('modalEditStudent'));
    const save=document.getElementById('saveStudent');
    const fieldMap={full_name:'Name',email:'Email',phone:'Phone',major:'Major',class_name:'Class',dob:'Dob',gender:'Gender',gpa:'Gpa',hometown:'Hometown',address:'Address'};
    const input=key=>document.getElementById('editStudent'+key);
    const errorMessage=message=>{feedback.textContent=message;feedback.classList.remove('d-none');};
    function resetEditor(create){
        form.reset();input('Id').value='';feedback.classList.add('d-none');feedback.textContent='';
        input('Code').readOnly=!create;input('Password').required=create;input('Password').disabled=!create;
        document.getElementById('studentPasswordRow').hidden=!create;
        document.getElementById('studentEditorTitle').textContent=create?'Thêm sinh viên':'Sửa thông tin sinh viên';
        save.textContent=create?'Tạo tài khoản':'Lưu thay đổi';save.disabled=false;
    }
    document.getElementById('addStudent').addEventListener('click',()=>{editorVersion++;resetEditor(true);modal.show();});
    document.getElementById('modalEditStudent').addEventListener('hidden.bs.modal',()=>{editorVersion++;input('Password').value='';});
    async function editStudent(id){
        const version=++editorVersion;resetEditor(false);save.disabled=true;modal.show();
        try{
            const response=await fetch('/api/profile/'+id),data=await response.json();
            if(!response.ok)throw Error(data.error || 'Không tải được hồ sơ.');
            if(version!==editorVersion)return;
            input('Id').value=data.id;input('Code').value=data.student_id || '';
            const values={...data,...data.management};
            Object.entries(fieldMap).forEach(([key,suffix])=>{
                let value=values[key] ?? '';
                if(key==='dob' && value){const parts=value.split('/');value=parts.length===3?parts.reverse().join('-'):'';}
                if(key==='major' && value && !Array.from(input(suffix).options).some(option=>option.value===value))input(suffix).add(new Option(value,value));
                input(suffix).value=value;
            });save.disabled=false;
        }catch(error){if(version===editorVersion)errorMessage(error.message);}
    }
    form.addEventListener('submit',async event=>{
        event.preventDefault();if(!form.reportValidity() || save.disabled)return;
        const id=input('Id').value,create=!id,payload={};
        Object.entries(fieldMap).forEach(([key,suffix])=>{payload[key]=input(suffix).value.trim();});
        if(payload.dob)payload.dob=payload.dob.split('-').reverse().join('/');
        if(create)Object.assign(payload,{role:'student',student_id:input('Code').value.trim().toUpperCase(),username:input('Code').value.trim().toLowerCase(),password:input('Password').value});
        save.disabled=true;feedback.classList.add('d-none');
        try{
            const response=await fetch(create?'/api/accounts':'/api/profile/'+id,{method:create?'POST':'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});
            const data=await response.json();if(!response.ok)throw Error(data.error || 'Không thể lưu sinh viên.');
            if(payload.major && !Array.from(major.options).some(option=>option.value===payload.major)){
                major.add(new Option(payload.major,payload.major));
                input('Major').add(new Option(payload.major,payload.major));
            }
            modal.hide();await load();window.showToast?.(create?'Đã tạo tài khoản sinh viên.':'Đã lưu thông tin sinh viên.','success');
        }catch(error){errorMessage(error.message);}
        finally{save.disabled=false;}
    });
    async function deleteStudent(card){
        const result=await Swal.fire({title:'Xóa tài khoản sinh viên?',text:`${card.dataset.studentName} · ${card.dataset.studentCode || 'Chưa có MSSV'}. Chỉ xóa được tài khoản chưa có hồ sơ nghiệp vụ; hồ sơ đã tham gia nhóm hoặc đề tài được giữ lại để bảo toàn lịch sử.`,icon:'warning',showCancelButton:true,confirmButtonText:'Xóa tài khoản',cancelButtonText:'Hủy',confirmButtonColor:'#dc3545',focusCancel:true});
        if(!result.isConfirmed)return;
        try{
            const response=await fetch('/api/profile/'+card.dataset.studentId,{method:'DELETE'}),data=await response.json();
            if(!response.ok)throw Error(data.error || 'Không thể xóa tài khoản.');
            await load();window.showToast?.('Đã xóa tài khoản sinh viên.','success');
        }catch(error){await Swal.fire({title:'Không thể xóa tài khoản',text:error.message,icon:'warning'});}
    }
    list.addEventListener('click',event=>{
        const page=event.target.closest('[data-student-page]');if(page && !page.disabled){load(Number(page.dataset.studentPage));return;}
        const action=event.target.closest('[data-student-action]'),card=action?.closest('[data-student-id]');
        if(!card)return;
        if(action.dataset.studentAction==='edit')editStudent(card.dataset.studentId);
        else if(action.dataset.studentAction==='delete')deleteStudent(card);
    });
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
