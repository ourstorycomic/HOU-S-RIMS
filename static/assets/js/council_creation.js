(function(){
    'use strict';
    const modal=document.getElementById('modalAddCouncil');if(!modal)return;
    const mode=document.getElementById('councilCreationMode'),result=document.getElementById('autoGroupResultContainer');
    const preview=document.getElementById('btnPreviewAutoGroup'),apply=document.getElementById('btnApplyAutoGroup');
    let reviewed=null,revision=0,saving=false,loading=false;
    const text=value=>portalEscape(value);
    const value=id=>document.getElementById(id).value.trim();
    const payload=()=>({batch_id:Number(modal.dataset.batchId),max_topics_per_council:Number(value('autoMaxTopics')),meeting_date:value('councilDate'),meeting_time:value('councilTime'),location:value('councilLocation'),decision_number:value('councilDecision'),name_prefix:value('councilName')});
    function invalidate(){revision++;reviewed=null;apply.disabled=true;result.innerHTML='<div class="text-center text-muted py-4">Chọn ngày giờ họp rồi xem phương án phân bổ.</div>';}
    window.setCouncilCreationMode=(selected='manual',editing=false)=>{
        mode.value=selected;document.getElementById('councilCreationModes').hidden=editing;
        const auto=selected==='auto';
        document.getElementById('councilManualPanel').hidden=auto;
        document.getElementById('councilAutoPanel').hidden=!auto;
        document.getElementById('btnSubmitCouncil').classList.toggle('d-none',auto);
        apply.classList.toggle('d-none',!auto);
        document.getElementById('councilNameLabel').textContent=auto?'Tiền tố tên hội đồng (tùy chọn)':'Tên hội đồng';
        document.getElementById('councilName').placeholder=auto?'Mặc định: Hội đồng NCKH + hướng nghiên cứu':'VD: Hội đồng nghiệm thu - Tiểu ban AI';
        invalidate();
    };
    mode.addEventListener('change',()=>window.setCouncilCreationMode(mode.value));
    ['councilName','councilDate','councilTime','councilLocation','councilDecision','autoMaxTopics'].forEach(id=>{
        document.getElementById(id).addEventListener('input',invalidate);
        document.getElementById(id).addEventListener('change',invalidate);
    });
    function showError(message){result.innerHTML=`<div class="alert alert-warning mb-0" role="alert">${text(message)}</div>`;}
    window.calcAutoGroupPreview=async()=>{
        if(loading || saving)return;
        invalidate();const version=revision,data=payload();
        if(!data.batch_id)return showError('Không có đợt đang hoạt động trong năm học đang xem.');
        if(!data.meeting_date || !data.meeting_time)return showError('Chọn ngày và giờ họp trước khi xem phương án.');
        loading=true;preview.disabled=true;result.textContent='Đang kiểm tra hồ sơ và lịch giảng viên...';
        try{
            const plan=await portalRequest('/api/councils/auto-group-topics',data);
            if(version!==revision)return;
            reviewed={data,councils:plan.councils};
            result.innerHTML=`<p class="fw-semibold">${plan.total_topics} đề tài · ${plan.total_councils} hội đồng</p>`+plan.councils.map(c=>`<section class="border rounded-3 p-3 mb-3"><h6 class="fw-bold text-break">${text(c.name)}</h6><ol class="small ps-3">${c.topics.map(t=>`<li class="mb-1 text-break">${text(t.title)}</li>`).join('')}</ol><dl class="row small mb-0"><dt class="col-sm-3">Chủ tịch</dt><dd class="col-sm-9 text-break">${text(c.president.full_name)}</dd><dt class="col-sm-3">Thư ký</dt><dd class="col-sm-9 text-break">${text(c.secretary.full_name)}</dd><dt class="col-sm-3">Ủy viên</dt><dd class="col-sm-9 mb-0 text-break">${c.members.map(m=>text(m.full_name)).join(', ')}</dd></dl></section>`).join('');
            apply.disabled=!plan.councils.length;
        }catch(error){if(version===revision)showError(error.message);}
        finally{loading=false;preview.disabled=false;}
    };
    window.applyAutoGroupCouncils=async()=>{
        if(!reviewed || saving || apply.disabled)return;
        const plan=reviewed,version=revision;
        const confirmation=await Swal.fire({title:'Thành lập hội đồng?',text:`Tạo ${plan.councils.length} hội đồng theo phương án đang xem và gửi lịch cho các thành viên.`,icon:'question',showCancelButton:true,confirmButtonText:'Xác nhận thành lập',cancelButtonText:'Xem lại',focusCancel:true});
        if(!confirmation.isConfirmed || version!==revision || mode.value!=='auto')return;
        saving=true;apply.disabled=true;preview.disabled=true;mode.disabled=true;apply.textContent='Đang thành lập...';
        try{
            const created=await portalRequest('/api/councils/auto-group-topics',{...plan.data,expected_plan:plan.councils,apply:true});
            saving=false;bootstrap.Modal.getInstance(modal)?.hide();
            await Swal.fire({title:'Đã thành lập hội đồng',text:created.message,icon:'success'});window.LiveUpdates.afterMutation();
        }catch(error){invalidate();showError(error.message);}
        finally{saving=false;preview.disabled=false;mode.disabled=false;apply.textContent='Thành lập theo phương án';}
    };
    modal.addEventListener('hide.bs.modal',event=>{if(saving)event.preventDefault();else invalidate();});
})();
