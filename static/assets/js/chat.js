const escapeChatText = value => String(value ?? '').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
// static/assets/js/chat.js
// Group and private messaging.

let chatPollInterval = null;
let activeChatId = null;
let activeChatType = "group";
let lastMessageCount = 0;
let lastMessageSignature = '';
let pendingUploadFile = null;
let chatSendInProgress = false;
let chatMembers = [];
let chatMembersRequest = 0;

function resetChatMembers() {
    chatMembersRequest++;
    chatMembers = [];
    const search = document.getElementById('sidebar-member-search');
    if (search) search.value = '';
    const count = document.getElementById('sidebar-member-count');
    if (count) count.textContent = '';
    const list = document.getElementById('sidebar-member-list');
    if (list) list.textContent = 'Đang tải thành viên...';
    const retry = document.getElementById('sidebar-members-retry');
    if (retry) retry.hidden = true;
}

function renderChatMembers() {
    const list = document.getElementById('sidebar-member-list');
    if (!list) return;
    const normalize = value => String(value || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/đ/g, 'd').replace(/Đ/g, 'D').toLocaleLowerCase('vi');
    const query = normalize(document.getElementById('sidebar-member-search')?.value).trim();
    const visible = chatMembers.filter(member => normalize(`${member.name} ${member.role_label}`).includes(query));
    list.replaceChildren();
    if (!visible.length) { list.textContent = query ? 'Không tìm thấy thành viên.' : 'Chưa có thành viên.'; return; }
    for (const member of visible) {
        const link = document.createElement('a');
        link.className = 'chat-member';
        link.href = `/profile/${Number(member.id)}`;
        link.target = '_blank'; link.rel = 'noopener noreferrer';
        link.setAttribute('aria-label', `Xem hồ sơ ${member.name} (mở tab mới)`);
        const avatar = document.createElement('span'); avatar.className = 'chat-member-avatar';
        avatar.textContent = member.name.slice(0, 2).toLocaleUpperCase('vi');
        if (member.avatar_url) {
            const img = document.createElement('img'); img.src = member.avatar_url; img.alt = ''; img.loading = 'lazy';
            img.addEventListener('error', () => img.remove(), {once: true}); avatar.append(img);
        }
        const info = document.createElement('span'); info.className = 'chat-member-info';
        const name = document.createElement('span'); name.className = 'chat-member-name';
        name.textContent = member.name + (Number(member.id) === getCurrentUserId() ? ' (Bạn)' : '');
        const role = document.createElement('span'); role.className = 'chat-member-role'; role.textContent = member.role_label;
        info.append(name, role); link.append(avatar, info); list.append(link);
    }
}

async function fetchChatMembers() {
    if (!activeChatId) return;
    const id = activeChatId, type = activeChatType, requestId = ++chatMembersRequest;
    const list = document.getElementById('sidebar-member-list');
    const retry = document.getElementById('sidebar-members-retry');
    if (!list) return;
    list.textContent = 'Đang tải thành viên...'; if (retry) retry.hidden = true;
    try {
        const response = await fetch(chatEndpoint(type, id, 'members'));
        if (!response.ok) throw Error('Không tải được danh sách thành viên.');
        const members = await response.json();
        if (requestId !== chatMembersRequest || activeChatId !== id || activeChatType !== type) return;
        chatMembers = members;
        document.getElementById('sidebar-member-count').textContent = `(${members.length})`;
        renderChatMembers();
    } catch (error) {
        if (requestId !== chatMembersRequest || activeChatId !== id || activeChatType !== type) return;
        list.textContent = 'Không tải được danh sách thành viên.';
        if (retry) retry.hidden = false;
    }
}

function chatEndpoint(type, id, resource) {
    if (type === 'community') return `/api/chat/community/${resource}`;
    return type === 'group' ? `/api/chat/${id}/${resource}` : `/api/chat/private/${id}/${resource}`;
}

window.syncCommunityConversation = community => {
    const section = document.getElementById('community-conversation');
    if (!section) return;
    section.hidden = !community;
    if (!community) {
        if (activeChatType === 'community' && activeChatId) {
            stopChatPolling();
            document.getElementById('chat-messages-container').textContent = 'Bạn không còn quyền tham gia nhóm NCKH chung.';
        }
        return;
    }
    const preview = section.querySelector('.chat-conversation-preview');
    preview.textContent = community.last_message || `${community.member_count} thành viên · Khoa, giảng viên và sinh viên`;
    const badge = section.querySelector('[data-community-unread]');
    badge.textContent = community.unread_count;
    badge.hidden = !community.unread_count;
    badge.setAttribute('aria-label', `${community.unread_count} tin nhắn chưa đọc`);
    section.querySelector('.chat-community-item').classList.toggle('is-unread', !!community.unread_count);
};

// Get current user ID embedded by Jinja in the page via meta tag
function getCurrentUserId() {
    const meta = document.querySelector('meta[name="current-user-id"]');
    return meta ? parseInt(meta.getAttribute('content')) : null;
}

const CHAT_POLL_ACTIVE_MS = 1500;
const CHAT_POLL_HIDDEN_MS = 15000;
function fitChatWorkspace(){
    const workspace=document.querySelector('.chat-workspace');
    if(!workspace || workspace.closest('.hidden'))return;
    const viewport=window.visualViewport;
    workspace.style.setProperty('--chat-available-height',Math.max(180,(viewport?.height || innerHeight)+(viewport?.offsetTop || 0)-Math.max(0,workspace.getBoundingClientRect().top)-16)+'px');
}
function openChatConversation(){
    document.querySelector('.chat-workspace')?.classList.add('is-conversation-open');
    fitChatWorkspace();
}
window.showChatConversationList=function(){
    stopChatPolling();document.querySelector('.chat-workspace')?.classList.remove('is-conversation-open');
    document.getElementById('chat-sidebar')?.classList.remove('active');
    fetchPrivateConversations();window.syncNotificationsLive?.(true);fitChatWorkspace();
};
window.addEventListener('resize',fitChatWorkspace,{passive:true});
window.visualViewport?.addEventListener('resize',fitChatWorkspace,{passive:true});
document.fonts?.ready.then(fitChatWorkspace);
document.addEventListener('click', event=>{
    const media=event.target.closest?.('.chat-message-media');
    if(!media || media.tagName!=='IMG')return;
    event.preventDefault();
    Swal.fire({imageUrl:media.src,imageAlt:media.alt || 'Ảnh đính kèm',showConfirmButton:false,
        showCloseButton:true,width:'min(1100px,95vw)',customClass:{image:'chat-lightbox-image'}});
});

function restartChatPolling(intervalMs) {
    if (chatPollInterval) clearInterval(chatPollInterval);
    if (activeChatId) {
        chatPollInterval = setInterval(fetchChatMessages, intervalMs);
    }
}

// Tự động điều chỉnh chu kỳ polling theo trạng thái tab trình duyệt
if (typeof document !== 'undefined' && !window.__chatVisibilityBound) {
    window.__chatVisibilityBound = true;
    document.addEventListener('visibilitychange', () => {
        if (document.hidden) {
            restartChatPolling(CHAT_POLL_HIDDEN_MS);
        } else if (activeChatId) {
            fetchChatMessages();
            restartChatPolling(CHAT_POLL_ACTIVE_MS);
        }
    });
}

function startChatPolling(groupId) {
    if (!groupId) return; // Never poll without a valid group
    activeChatId = groupId;
    window.activeChatId = groupId;
    window.activeChatType = activeChatType;
    resetChatMembers();
    lastMessageSignature = '';
    isFetchingChat=false;
    currentSearchQuery='';
    const messages=document.getElementById('chat-messages-container');if(messages)messages.innerHTML='<div class="notice-empty" role="status">Đang tải cuộc trò chuyện...</div>';
    document.getElementById('chat-sidebar')?.classList.remove('active');
    lastMessageCount = -1; // Reset so messages re-render on group switch
    if (document.getElementById('chat-sidebar')?.classList.contains('active')) {
        fetchChatMedia();
    }

    if (chatPollInterval) clearInterval(chatPollInterval);

    fetchChatMessages(true);
    chatPollInterval = setInterval(fetchChatMessages, CHAT_POLL_ACTIVE_MS);
}

function stopChatPolling() {
    if (chatPollInterval) {
        clearInterval(chatPollInterval);
        chatPollInterval = null;
    }
    activeChatId = null;
    window.activeChatId = null;
    resetChatMembers();
}

let currentSearchQuery = '';
let isFetchingChat = false;
async function fetchChatMessages(forceRender = false) {
    if (!activeChatId || (chatSendInProgress && !forceRender)) return;
    if(!forceRender && (document.hidden || document.getElementById('main-chat-area')?.closest('.hidden')))return;
    if (isFetchingChat && !forceRender) return;

    isFetchingChat = true;
    try {
        const endpoint = chatEndpoint(activeChatType, activeChatId, 'messages');
        const requestedId=activeChatId,requestedType=activeChatType;
        const response = await fetch(endpoint);
        if (!response.ok) {
            if([403,404].includes(response.status) && activeChatId===requestedId && activeChatType===requestedType){
                stopChatPolling();
                const container=document.getElementById('chat-messages-container');if(container)container.textContent='Cuộc trò chuyện đã bị xóa hoặc bạn không còn quyền tham gia.';
                document.getElementById('chat-sidebar')?.classList.remove('active');
            }
            return;
        }

        const messages = await response.json();
        if(activeChatId!==requestedId || activeChatType!==requestedType)return;
        if(chatSendInProgress && !forceRender)return;

        const signature=JSON.stringify(messages.map(message=>[message.id,message.content,message.is_read,message.file_url,message.meta_data]));
        if (signature !== lastMessageSignature || forceRender) {
            lastMessageSignature=signature;
            renderChatMessages(messages);
            lastMessageCount = messages.length;
            window.syncNotificationsLive?.(true);
            if (activeChatType === 'private') {
                fetchPrivateConversations();
            }
        }
    } catch (error) {
        console.error('Error fetching chat messages:', error);
    } finally {
        isFetchingChat = false;
    }
}

function createChatMessage(message, sending = false) {
    const own=Number(message.sender_id)===Number(getCurrentUserId());
    const time=String(message.timestamp || '').split(' ')[0];
    const element=document.createElement('div');
    element.className='chat-message'+(own?' is-mine':'')+(sending?' is-sending':'');
    let content=String(message.content || '').replace(/^(?:📢|📩)\s*/,'');
    content=uiRichText(content.includes('&')?'<div>'+content+'</div>':content).replace(/\*\*([^*]+)\*\*/g,'<strong>$1</strong>');
    let extra='';
    if(message.message_type==='invitation' && !own){
        let meta={};try{meta=JSON.parse(message.meta_data || '{}');}catch{}
        content='<strong class="chat-invitation-title">Lời mời tham gia nhóm nghiên cứu</strong>'+content;
        if(meta.invite_status==='accepted')extra='<div class="chat-message-status">Đã đồng ý tham gia</div>';
        else if(meta.invite_status==='rejected')extra='<div class="chat-message-status">Đã từ chối lời mời</div>';
        else if(Number(meta.invite_group_id))extra=`<div class="chat-invitation-actions"><button type="button" class="notice-button primary" onclick="respondInvitation(${Number(meta.invite_group_id)},'accepted',${Number(message.id)})">Đồng ý</button><button type="button" class="notice-button" onclick="respondInvitation(${Number(meta.invite_group_id)},'rejected',${Number(message.id)})">Từ chối</button></div>`;
    }else if(message.file_url || message.file_name){
        const url=uiText(message.file_url || '');
        if(['image','sticker'].includes(message.message_type))extra=`<a href="${url}" target="_blank" rel="noopener noreferrer"><img src="${url}" alt="Ảnh đính kèm" class="chat-message-media"></a>`;
        else if(message.message_type==='video')extra=`<video src="${url}" class="chat-message-media" controls></video>`;
        else extra=`<div class="chat-attachment"><span>${uiText(message.file_name || 'Tài liệu đính kèm')}</span><a ${url?`href="${url}" target="_blank" rel="noopener noreferrer"`:'aria-disabled="true"'}>Tải về</a></div>`;
    }
    const status=sending?'Đang gửi…':message.is_read?'Đã đọc':'Đã gửi';
    // Keep body content inline in the markup: pre-wrap must not preserve template indentation.
    const roleLabel = activeChatType === 'community' ? ({faculty:'Khoa',admin:'Quản trị',lecturer:'Giảng viên',student:'Sinh viên'}[message.sender_role] || '') : '';
    element.innerHTML=`<div class="chat-message-meta">${own?'Bạn':uiText(message.sender_name)}${roleLabel?' · '+roleLabel:''} · ${uiText(time)}</div><div class="chat-message-body">${content}${extra}</div>${own?`<div class="chat-message-status" role="status">${status}</div>`:''}`;
    return element;
}

function renderChatMessages(messages) {
    const container=document.getElementById('chat-messages-container');if(!container)return;
    const shouldScroll=!container.innerHTML || container.scrollHeight-container.scrollTop-container.clientHeight<96;
    container.innerHTML='';
    if(!messages?.length){container.innerHTML='<div class="notice-empty">Chưa có tin nhắn. Bắt đầu cuộc trò chuyện tại đây.</div>';return;}
    let lastDate='';
    for(const message of messages){
        const date=String(message.timestamp || '').split(' ').slice(1).join(' ');
        if(date!==lastDate){const divider=document.createElement('div');divider.className='chat-day-label';divider.textContent=date;container.appendChild(divider);lastDate=date;}
        container.appendChild(createChatMessage(message));
    }
    if(shouldScroll)container.scrollTop=container.scrollHeight;
    if(currentSearchQuery)window.searchVisibleChatMessages?.();
}

// Show a quick profile popup (mini card) instead of navigating away
function showProfilePopup(userId, userName) {
    if(!userName){viewPublicProfile(userId);return;}
    const shortName = userName.substring(0, 2).toUpperCase();
    const existing = document.getElementById('profile-popup-overlay');
    if (existing) existing.remove();
    
    const overlay = document.createElement('div');
    overlay.id = 'profile-popup-overlay';
    overlay.style.cssText = 'position:fixed;top:0;left:0;width:100%;height:100%;z-index:9999;display:flex;align-items:center;justify-content:center;background:rgba(0,0,0,0.3);';
    overlay.onclick = (e) => { if(e.target === overlay) overlay.remove(); };
    overlay.innerHTML = `
        <div class="card border-0 shadow-lg rounded-4 overflow-hidden" style="width:320px;">
            <div style="height:80px;background:linear-gradient(135deg,#6366f1,#8b5cf6);"></div>
            <div class="card-body text-center pt-0">
                <div class="bg-primary text-white rounded-circle d-inline-flex align-items-center justify-content-center fw-bold shadow" 
                     style="width:70px;height:70px;font-size:24px;margin-top:-35px;border:4px solid white;background:linear-gradient(135deg,#6366f1,#4f46e5)!important;">
                    ${uiText(shortName)}
                </div>
                <h5 class="fw-bold mt-2 mb-0">${uiText(userName)}</h5>
                <p class="text-muted small mb-3">Thành viên</p>
                <div class="d-flex gap-2 justify-content-center">
                    <a href="/profile/${userId}" class="btn btn-outline-primary rounded-pill px-3 py-2 fw-bold">
                        <i class="fa-regular fa-id-badge me-1"></i> Xem Profile
                    </a>
                    <button class="btn btn-primary rounded-pill px-3 py-2 fw-bold" onclick="document.getElementById('profile-popup-overlay').remove(); startPrivateChat(${userId}, ${uiArgument(userName)})">
                        <i class="fa-brands fa-facebook-messenger me-1"></i> Nhắn tin
                    </button>
                </div>
            </div>
        </div>`;
    document.body.appendChild(overlay);
}

// Accept/Reject invitation from chat bubble
async function respondInvitation(groupId, action, msgId) {
    return window.handleGroupInvitation(groupId,action,msgId);
}

function cancelChatUpload() {
    pendingUploadFile = null;
    const fileInput = document.getElementById('chat-file-input');
    if (fileInput) fileInput.value = '';
    const preview = document.getElementById('chat-upload-preview');
    if (preview) preview.classList.add('d-none');
}

async function sendChatMessage(groupId) {
    if (chatSendInProgress) return;
    const targetGroup = groupId || activeChatId;
    const targetType = activeChatType;
    if (!targetGroup) {
        Swal.fire('Chưa chọn nhóm', 'Vui lòng chọn nhóm chat trước khi gửi.', 'warning');
        return;
    }

    const inputField = document.getElementById('chat-input-field');
    const draft = inputField ? inputField.value : '';
    const content = draft.trim();
    
    if (!content && !pendingUploadFile) return;

    const messageContent = escapeChatText(content);
    const fileToUpload = pendingUploadFile;

    // Keep the draft until the server acknowledges it.
    const container = document.getElementById('chat-messages-container');
    const myUserId = getCurrentUserId();
    const now = new Date();
    const timeStr = String(now.getHours()).padStart(2, '0') + ':' + String(now.getMinutes()).padStart(2, '0');

    if (container) {
        const placeholder = container.querySelector('.notice-empty, .text-center.py-5');
        if (placeholder) placeholder.remove();
    }

    let tempBlobUrl = null;
    let previewType='text';
    if(fileToUpload){
        const extension=fileToUpload.name.split('.').pop().toLowerCase();
        previewType=['jpg','jpeg','png','gif','webp'].includes(extension)?'image':['mp4','webm','ogg'].includes(extension)?'video':'file';
        if(previewType==='image' || previewType==='video')tempBlobUrl=URL.createObjectURL(fileToUpload);
    }
    let tempBubble = null;
    if(container){
        tempBubble=createChatMessage({sender_id:myUserId,timestamp:timeStr,content:messageContent,
            message_type:previewType,file_url:tempBlobUrl,file_name:fileToUpload?.name || null},true);
        container.appendChild(tempBubble);
        container.scrollTop=container.scrollHeight;
    }

    chatSendInProgress = true;
    const sendButton = document.getElementById('chat-send-btn');
    const wasDisabled = sendButton?.disabled;
    if (sendButton) sendButton.disabled = true;

    let messageType = 'text';
    let fileUrl = null;
    let fileName = null;
    let stage = 'message';

    try {
        if (fileToUpload) {
            stage = 'upload';
            const formData = new FormData();
            formData.append('file', fileToUpload);

            const uploadRes = await fetch(chatEndpoint(targetType, targetGroup, 'upload'), {
                method: 'POST',
                body: formData
            });

            if (!uploadRes.ok) {
                const err = await uploadRes.json().catch(() => ({}));
                throw new Error(err.error || 'Không tải được tệp đính kèm. Vui lòng thử lại.');
            }

            const uploadData = await uploadRes.json();
            fileUrl = uploadData.file_url;
            fileName = uploadData.file_name;

            const ext = fileName.split('.').pop().toLowerCase();
            if (['jpg','jpeg','png','gif','webp'].includes(ext)) {
                messageType = 'image';
            } else if (['mp4','webm','ogg'].includes(ext)) {
                messageType = 'video';
            } else {
                messageType = 'file';
            }
        }

        stage = 'message';
        const payload = { 
            content: messageContent,
            message_type: messageType,
            file_url: fileUrl,
            file_name: fileName
        };
        if (myUserId) payload.sender_id = myUserId;

        const response = await fetch(chatEndpoint(targetType, targetGroup, 'messages'), {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload)
        });

        if (response.ok) {
            if (activeChatId === targetGroup && activeChatType === targetType) {
                if (inputField && inputField.value === draft) inputField.value = '';
                if (pendingUploadFile === fileToUpload) cancelChatUpload();
            }
            if (tempBubble) {
                tempBubble.className='chat-message is-mine';
                const statusEl=tempBubble.querySelector('.chat-message-status');
                if(statusEl)statusEl.textContent='Đã gửi';
            }
            // Đồng bộ dữ liệu chính thức từ server
            if (activeChatId === targetGroup && activeChatType === targetType) await fetchChatMessages(true);
            if (targetType === 'private') {
                fetchPrivateConversations();
            }
        } else {
            const err = await response.json().catch(() => ({}));
            throw new Error(err.error || 'Không gửi được tin nhắn. Vui lòng thử lại.');
        }
    } catch (error) {
        if (tempBubble) tempBubble.remove();
        console.error('Error sending message:', error);
        Swal.fire({
            title: stage === 'upload' ? 'Không tải được tệp' : 'Không gửi được tin nhắn',
            text: error instanceof TypeError ? 'Mất kết nối tới máy chủ. Nội dung đang soạn vẫn được giữ lại, vui lòng thử lại.' : error.message,
            icon: 'error'
        });
    } finally {
        chatSendInProgress = false;
        if (sendButton) sendButton.disabled = wasDisabled;
        if (tempBlobUrl) URL.revokeObjectURL(tempBlobUrl);
    }
}

function initChatUI() {
    const main=document.getElementById('main-chat-area');
    if(main){
        const row=main.parentElement,workspace=row.parentElement;
        workspace.classList.add('chat-workspace');row.classList.add('chat-layout');
        row.firstElementChild.classList.add('chat-conversations');
        if(!document.getElementById('chat-back-button')){
            const button=document.createElement('button');button.id='chat-back-button';button.type='button';
            button.className='btn btn-light btn-sm chat-back-button';button.textContent='← Hội thoại';button.setAttribute('aria-label','Quay lại danh sách hội thoại');
            button.onclick=window.showChatConversationList;main.firstElementChild.prepend(button);
        }
        fitChatWorkspace();
        const target=new URLSearchParams(location.search).get('target_id');
        if(target && /^\d+$/.test(target) && !workspace.dataset.targetOpened){
            workspace.dataset.targetOpened='1';
            fetch('/api/profile/'+target).then(async response=>{
                if(!response.ok)throw new Error('Không tìm thấy người nhận.');
                const user=await response.json();startPrivateChat(user.id,user.full_name);
            }).catch(error=>window.showToast?.(error.message,'error'));
        }
    }
    var inputField = document.getElementById('chat-input-field');
    if (inputField && !inputField.dataset.bound) {
        inputField.dataset.bound = 'true';
        inputField.addEventListener('keypress', function(e) {
            if (e.key === 'Enter') {
                e.preventDefault();
                var btn = document.getElementById('chat-send-btn');
                if (btn) btn.click();
            }
        });
    }

    // File input handler
    const fileInput = document.getElementById('chat-file-input');
    if (fileInput && !fileInput.dataset.bound) {
        fileInput.dataset.bound = 'true';
        fileInput.addEventListener('change', function(e) {
            if (e.target.files.length > 0) {
                pendingUploadFile = e.target.files[0];
                const preview = document.getElementById('chat-upload-preview');
                const previewName = document.getElementById('chat-preview-name');
                const previewIcon = document.getElementById('chat-preview-icon');
                
                if (preview && previewName && previewIcon) {
                    previewName.textContent = pendingUploadFile.name;
                    // change icon based on file type
                    const ext = pendingUploadFile.name.split('.').pop().toLowerCase();
                    if (['jpg','jpeg','png','gif','webp'].includes(ext)) {
                        previewIcon.innerHTML = '<i class="fa-regular fa-image"></i>';
                    } else if (['mp4','webm','ogg'].includes(ext)) {
                        previewIcon.innerHTML = '<i class="fa-solid fa-film"></i>';
                    } else {
                        previewIcon.innerHTML = '<i class="fa-solid fa-file"></i>';
                    }
                    
                    preview.classList.remove('d-none');
                }
            }
        });
    }

    // Emoji and Sticker picker handlers
    const emojiBtn = document.getElementById('emoji-picker-btn');
    const emojiContainer = document.getElementById('emoji-picker-container');
    
    if (emojiBtn && emojiContainer && !emojiBtn.dataset.bound) {
        emojiBtn.dataset.bound = 'true';
        emojiBtn.addEventListener('click', function(e) {
            e.stopPropagation();
            emojiContainer.classList.toggle('d-none');
        });
        
        // Tab switching
        const tabs = emojiContainer.querySelectorAll('.picker-tab');
        const tabContents = emojiContainer.querySelectorAll('.picker-tab-content');
        
        tabs.forEach(tab => {
            tab.addEventListener('click', function(e) {
                e.stopPropagation();
                // Remove active from all tabs
                tabs.forEach(t => t.classList.remove('active'));
                tabContents.forEach(c => c.classList.add('d-none'));
                
                // Add active to clicked
                this.classList.add('active');
                const targetId = this.getAttribute('data-target');
                const targetContent = document.getElementById(targetId);
                if (targetContent) targetContent.classList.remove('d-none');
            });
        });
        
        // Add emoji to input
        const emojis = emojiContainer.querySelectorAll('.emoji-item');
        emojis.forEach(item => {
            item.addEventListener('click', function(e) {
                e.stopPropagation();
                const emoji = this.textContent;
                const f = document.getElementById('chat-input-field');
                if (f) {
                    f.value += emoji;
                    f.focus();
                }
            });
        });
        
        // Send sticker
        const stickers = emojiContainer.querySelectorAll('.sticker-item');
        stickers.forEach(item => {
            const fail=()=>{item.hidden=true;item.removeAttribute('data-url');};
            item.addEventListener('error',fail);if(item.complete&&!item.naturalWidth)fail();
            item.addEventListener('click', async function(e) {
                e.stopPropagation();
                emojiContainer.classList.add('d-none');
                
                const stickerUrl = this.getAttribute('data-url');
                if (!stickerUrl || !activeChatId || chatSendInProgress) return;
                const targetId=activeChatId;
                const targetType=activeChatType;
                const myId=getCurrentUserId();
                const sPayload={content:'Đã gửi một nhãn dán',message_type:'sticker',file_url:stickerUrl,file_name:'sticker.png'};
                if(myId)sPayload.sender_id=myId;
                
                // Send sticker directly with optimistic display
                const container = document.getElementById('chat-messages-container');
                const now = new Date();
                const timeStr = String(now.getHours()).padStart(2, '0') + ':' + String(now.getMinutes()).padStart(2, '0');
                let tempSticker = null;
                if (container) {
                    const placeholder = container.querySelector('.notice-empty, .text-center.py-5');
                    if (placeholder) placeholder.remove();
                    tempSticker=createChatMessage({...sPayload,sender_id:myId,timestamp:timeStr},true);
                    container.appendChild(tempSticker);
                    container.scrollTop = container.scrollHeight;
                }

                chatSendInProgress=true;
                try {
                    const response = await fetch(chatEndpoint(targetType, targetId, 'messages'), {
                        method: 'POST',
                        headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify(sPayload)
                    });

                    if (response.ok) {
                        if(tempSticker){
                            tempSticker.classList.remove('is-sending');
                            tempSticker.querySelector('.chat-message-status').textContent='Đã gửi';
                        }
                        if(activeChatId===targetId && activeChatType===targetType)await fetchChatMessages(true);
                        if (targetType === 'private') {
                            fetchPrivateConversations();
                        }
                    } else if (tempSticker) {
                        tempSticker.remove();
                    }
                } catch (error) {
                    if (tempSticker) tempSticker.remove();
                    console.error('Error sending sticker:', error);
                } finally {
                    chatSendInProgress=false;
                }
            });
        });
        
        // Close when clicking outside
        document.addEventListener('click', function(e) {
            if (!emojiContainer.contains(e.target) && e.target !== emojiBtn) {
                emojiContainer.classList.add('d-none');
            }
        });
    }

    // Search toggle and debounce
    const chatSearchBtn = document.getElementById('chat-search-btn');
    const chatSearchContainer = document.getElementById('chat-search-container');
    const chatSearchInput = document.getElementById('chat-search-input');

    if (chatSearchBtn && chatSearchContainer && chatSearchInput && !chatSearchBtn.dataset.bound) {
        chatSearchBtn.dataset.bound='true';
        const result=document.createElement('span');result.className='chat-search-status small text-muted';result.setAttribute('role','status');result.setAttribute('aria-live','polite');
        chatSearchContainer.after(result);
        let activeMatch=-1,matches=[];
        window.searchVisibleChatMessages=function(next=false){
            currentSearchQuery=chatSearchInput.value.trim().toLocaleLowerCase('vi');
            document.querySelectorAll('.chat-message-body').forEach(node=>node.classList.remove('chat-search-match'));
            matches=Array.from(document.querySelectorAll('.chat-message-body')).filter(node=>currentSearchQuery && node.textContent.toLocaleLowerCase('vi').includes(currentSearchQuery));
            matches.forEach(node=>node.classList.add('chat-search-match'));
            activeMatch=next ? (activeMatch+1)%Math.max(1,matches.length) : 0;
            result.textContent=currentSearchQuery ? matches.length ? `${activeMatch+1}/${matches.length} kết quả trong tin đã tải` : 'Không có kết quả trong tin đã tải' : '';
            matches[activeMatch]?.scrollIntoView({block:'center',behavior:'smooth'});
        };
        chatSearchBtn.addEventListener('click',()=>{
            const open=chatSearchContainer.style.width==='0px' || !chatSearchContainer.style.width;
            chatSearchContainer.style.width=open?'min(250px, 40vw)':'0px';chatSearchContainer.style.opacity=open?'1':'0';
            if(open)chatSearchInput.focus();else{chatSearchInput.value='';window.searchVisibleChatMessages();}
        });
        chatSearchInput.addEventListener('input',()=>window.searchVisibleChatMessages());
        chatSearchInput.addEventListener('keydown',event=>{if(event.key==='Enter'){event.preventDefault();window.searchVisibleChatMessages(true);}});
    }

    const chatInfoBtn=document.getElementById('chat-info-btn'),chatSidebar=document.getElementById('chat-sidebar');
    if(chatInfoBtn && chatSidebar && !chatInfoBtn.dataset.bound){
        chatInfoBtn.dataset.bound='true';
        const close=document.createElement('button');close.type='button';close.className='btn-close chat-info-close';close.setAttribute('aria-label','Đóng thông tin hội thoại');
        close.onclick=()=>chatSidebar.classList.remove('active');chatSidebar.prepend(close);
        chatInfoBtn.addEventListener('click',()=>{chatSidebar.classList.toggle('active');if(chatSidebar.classList.contains('active')&&activeChatId){fetchChatMedia();fetchChatMembers();}});
        document.addEventListener('keydown',event=>{if(event.key==='Escape')chatSidebar.classList.remove('active');});
    }
    const memberSearch=document.getElementById('sidebar-member-search');
    if(memberSearch && !memberSearch.dataset.bound){memberSearch.dataset.bound='true';memberSearch.addEventListener('input',renderChatMembers);}
    const memberRetry=document.getElementById('sidebar-members-retry');
    if(memberRetry && !memberRetry.dataset.bound){memberRetry.dataset.bound='true';memberRetry.addEventListener('click',fetchChatMembers);}

    // User Search Autocomplete
    const userSearchInput = document.getElementById('user-search-input');
    const userSearchDropdown = document.getElementById('user-search-dropdown');

    if (userSearchInput && userSearchDropdown && !userSearchInput.dataset.bound) {
        userSearchInput.dataset.bound = 'true';
        let userSearchTimeout = null;
        userSearchInput.addEventListener('input', (e) => {
            const q = e.target.value.trim();
            if (!q) {
                userSearchDropdown.classList.remove('show');
                return;
            }
            
            if (userSearchTimeout) clearTimeout(userSearchTimeout);
            userSearchTimeout = setTimeout(async () => {
                try {
                    const res = await fetch(`/api/chat/users/search?q=${encodeURIComponent(q)}`);
                    const users = await res.json();
                    if (users.length === 0) {
                        userSearchDropdown.innerHTML = '<div class="px-3 py-2 text-muted small">Không tìm thấy kết quả</div>';
                    } else {
                        userSearchDropdown.innerHTML = users.map(u => `
                            <a href="javascript:void(0)" class="dropdown-item py-2 border-bottom" onclick="startPrivateChat(${u.id}, ${uiArgument(u.name)}); document.getElementById('user-search-input').value=''; document.getElementById('user-search-dropdown').classList.remove('show');">
                                <div class="fw-bold">${uiText(u.name)}</div>
                                <small class="text-muted">${uiText(u.code)} - ${u.role}</small>
                            </a>
                        `).join('');
                    }
                    userSearchDropdown.classList.add('show');
                } catch (err) {
                    console.error(err);
                }
            }, 300);
        });
        
        document.addEventListener('click', (e) => {
            if (!userSearchInput.contains(e.target) && !userSearchDropdown.contains(e.target)) {
                userSearchDropdown.classList.remove('show');
            }
        });
    }

    // Fetch on load if tabs exist
    const privateTabBtn = document.getElementById('private-tab');
    if (privateTabBtn && !privateTabBtn.dataset.bound) {
        privateTabBtn.dataset.bound = 'true';
        privateTabBtn.addEventListener('shown.bs.tab', () => {
            fetchPrivateConversations();
            // When in private tab, always hide "Cập nhật tên đề tài"
            const btn = document.getElementById('btnChatUpdateTopicTitle');
            if (btn) btn.classList.add('d-none');
        });
    }

    const groupsTabBtn = document.getElementById('groups-tab');
    if (groupsTabBtn && !groupsTabBtn.dataset.bound) {
        groupsTabBtn.dataset.bound = 'true';
        groupsTabBtn.addEventListener('shown.bs.tab', () => {
            if (activeChatType === 'community') return;
            const activeGroup = document.querySelector('.chat-group-item.border-primary') || document.querySelector('.chat-group-item');
            if (activeGroup) {
                const gId = activeGroup.getAttribute('data-group-id');
                const isAppr = activeGroup.getAttribute('data-is-approved') === 'true';
                const name = (activeGroup.querySelector('span')?.textContent || '').trim();
                updateChatHeader(name, gId, 'group', isAppr);
            } else if (document.getElementById('community-conversation')?.hidden === false) {
                updateChatHeader('NCKH chung', 'community', 'community');
            }
        });
    }
}

window.initChatUI = initChatUI;
document.addEventListener('DOMContentLoaded', initChatUI);
window.addEventListener('beforeunload', stopChatPolling);

function updateChatHeader(chatName, chatId, chatType="group", isApproved=null) {
    openChatConversation();
    activeChatType = chatType;
    window.activeChatType = chatType;
    var headerName = document.getElementById('chat-header-name');
    var headerAvatar = document.getElementById('chat-header-avatar');
    if (headerName) {
        headerName.textContent = chatName;
        if (headerName.nextElementSibling) {
            headerName.nextElementSibling.textContent = chatType === 'community'
                ? 'Khoa, giảng viên và sinh viên các đề tài đã duyệt'
                : chatType === 'group' ? 'Nhóm đề tài NCKH' : 'Trò chuyện riêng';
        }
    }
    if (headerAvatar) {
        headerAvatar.textContent = chatType === 'community' ? 'NC' : chatType === 'group' ? 'N' : chatName.slice(0, 2).toUpperCase();
    }
    
    // Toggle "Cập nhật tên đề tài": CHỈ hiện trong nhóm khi đề tài đã được Khoa phê duyệt chính thức
    const updateTitleBtn = document.getElementById('btnChatUpdateTopicTitle');
    if (updateTitleBtn) {
        if (chatType === 'group') {
            let approved = isApproved;
            if (approved === null || approved === undefined) {
                const activeItem = document.querySelector(`.chat-group-item[data-group-id="${chatId}"]`);
                approved = activeItem ? (activeItem.getAttribute('data-is-approved') === 'true') : false;
            }
            if (approved) {
                updateTitleBtn.classList.remove('d-none');
            } else {
                updateTitleBtn.classList.add('d-none');
            }
        } else {
            // Khi chat cá nhân hoặc không phải nhóm -> Luôn ẩn
            updateTitleBtn.classList.add('d-none');
        }
    }
    
    // Switch UI tab based on type
    const tabId = chatType === 'private' ? 'private-tab' : 'groups-tab';
    const tabBtn = document.getElementById(tabId);
    if(tabBtn) {
        const bsTab = new bootstrap.Tab(tabBtn);
        bsTab.show();
    }
    
    // Highlight the selected item in the list
    document.querySelectorAll('.chat-community-item, .chat-group-item, .list-group-item[data-user-id]').forEach(el => {
        el.classList.remove('bg-light', 'border-start', 'border-primary', 'border-4', 'active', 'is-active');
    });
    
    if (chatType === 'group') {
        const activeItem = document.querySelector(`.chat-group-item[data-group-id="${chatId}"]`);
        if (activeItem) {
            activeItem.classList.add('bg-light', 'border-start', 'border-primary', 'border-4');
        }
    } else if (chatType === 'community') {
        document.querySelector('.chat-community-item')?.classList.add('is-active');
    } else {
        const activeItem = document.querySelector(`.list-group-item[data-user-id="${chatId}"]`);
        if (activeItem) {
            activeItem.classList.add('bg-light', 'border-start', 'border-primary', 'border-4');
        }
    }
    
    startChatPolling(chatId);
}

function startPrivateChat(userId, userName) {
    const myUserId = getCurrentUserId();
    if (Number(userId) === Number(myUserId)) return;
    openChatConversation();

    // Pin this target so fetchPrivateConversations always keeps them in the list
    pinnedPrivateTarget = { id: userId, name: userName };
    activeChatType = "private";
    window.activeChatType = "private";
    
    // Hide "Cập nhật tên đề tài" in private chat
    const updateTitleBtn = document.getElementById('btnChatUpdateTopicTitle');
    if (updateTitleBtn) {
        updateTitleBtn.classList.add('d-none');
    }
    
    // 1. Switch to private tab
    const privateTabBtn = document.getElementById('private-tab');
    if (privateTabBtn) {
        try {
            if (typeof bootstrap !== 'undefined' && bootstrap.Tab) {
                bootstrap.Tab.getOrCreateInstance(privateTabBtn).show();
            } else {
                privateTabBtn.click();
            }
        } catch (e) {
            privateTabBtn.click();
        }
    }
    
    // 2. Update Header
    const headerName = document.getElementById('chat-header-name');
    if (headerName) {
        headerName.textContent = userName;
        if (headerName.nextElementSibling) {
            headerName.nextElementSibling.textContent = 'Trò chuyện riêng';
        }
    }
    const headerAvatar = document.getElementById('chat-header-avatar');
    if (headerAvatar) {
        headerAvatar.innerHTML = '<i class="fa-solid fa-user"></i>';
    }

    // 3. Start polling for this specific user's private messages
    startChatPolling(userId);

    // 4. Update sidebar list immediately and fetch conversation list
    const list = document.getElementById('private-chat-list');
    if (list) {
        list.querySelectorAll('.list-group-item').forEach(el => el.classList.remove('active', 'bg-light', 'border-start', 'border-primary', 'border-4'));
        const existingItem = list.querySelector(`[data-user-id="${userId}"]`);
        if (!existingItem) {
            const placeholder = list.querySelector('.text-center');
            if (placeholder) placeholder.remove();
            
            const newItem = document.createElement('a');
            newItem.href = 'javascript:void(0)';
            newItem.className = 'list-group-item list-group-item-action py-3 border-0 border-bottom active';
            newItem.setAttribute('data-user-id', userId);
            newItem.onclick = () => startPrivateChat(userId, userName);
            newItem.innerHTML = `
                <div class="d-flex w-100 justify-content-between align-items-center">
                    <div class="d-flex align-items-center gap-3">
                        <div class="bg-primary text-white rounded-circle d-flex align-items-center justify-content-center fw-bold" style="width: 45px; height: 45px;">
                            ${uiText(userName.substring(0, 2).toUpperCase())}
                        </div>
                        <div>
                            <h6 class="mb-1 fw-bold text-dark" style="font-size: 15px;">${uiText(userName)}</h6>
                            <small class="text-muted">Bắt đầu cuộc trò chuyện...</small>
                        </div>
                    </div>
                </div>`;
            list.prepend(newItem);
        } else {
            existingItem.classList.add('active');
        }
    }
    
    fetchPrivateConversations();
}

window.openPrivateChatWithUser = function(userId, userName) {
    if (!userId) return;
    if (typeof switchTab === 'function') {
        const chatNav = document.querySelector('a[href*="s-chat"]');
        switchTab('s-chat', chatNav);
    } else {
        window.location.hash = '#s-chat';
    }
    setTimeout(() => {
        startPrivateChat(userId, userName);
    }, 120);
};

async function fetchChatMedia() {
    if (!activeChatId) return;
    try {
        const endpoint = chatEndpoint(activeChatType, activeChatId, 'media');
        const response = await fetch(endpoint);
        if (!response.ok) return;
        const data = await response.json();
        
        // Populate media grid
        const mediaGrid = document.getElementById('sidebar-media-grid');
        if (mediaGrid) {
            if (data.images_videos.length === 0) {
                mediaGrid.innerHTML = '<div class="text-muted small text-center w-100 py-3">Không có ảnh/video</div>';
            } else {
                mediaGrid.innerHTML = data.images_videos.map(m => {
                    if (m.type === 'video') {
                        return `<video src="${m.url}" class="media-item" onclick="window.open(${uiArgument(m.url)})"></video>`;
                    } else {
                        return `<img src="${m.url}" class="media-item" onclick="window.open(${uiArgument(m.url)})">`;
                    }
                }).join('');
            }
        }

        // Populate files
        const fileList = document.getElementById('sidebar-file-list');
        if (fileList) {
            if (data.files.length === 0) {
                fileList.innerHTML = '<div class="text-muted small text-center w-100 py-3">Không có file</div>';
            } else {
                fileList.innerHTML = data.files.map(f => `
                    <div class="file-list-item">
                        <i class="fa-solid fa-file text-primary fs-4 me-3"></i>
                        <div class="overflow-hidden">
                            <div class="text-truncate text-dark fw-bold" style="font-size:13px;"><a href="${f.url}" target="_blank" class="text-dark text-decoration-none">${uiText(f.name)}</a></div>
                            <small class="text-muted">${f.timestamp}</small>
                        </div>
                    </div>
                `).join('');
            }
        }

        // Populate links
        const linkList = document.getElementById('sidebar-link-list');
        if (linkList) {
            if (data.links.length === 0) {
                linkList.innerHTML = '<div class="text-muted small text-center w-100 py-3">Không có link</div>';
            } else {
                linkList.innerHTML = data.links.map(l => `
                    <div class="link-list-item">
                        <a href="${uiText(l.url)}" target="_blank" rel="noopener noreferrer" class="text-primary text-truncate d-block small">${uiText(l.url)}</a>
                        <small class="text-muted">${l.timestamp}</small>
                    </div>
                `).join('');
            }
        }
    } catch (e) {
        console.error('Error fetching media:', e);
    }
}

// pinnedPrivateTarget: { id, name } - set when opening chat from profile
let pinnedPrivateTarget = null;

async function fetchPrivateConversations() {
    const list = document.getElementById('private-chat-list');
    if (!list) return;
    
    try {
        const res = await fetch('/api/chat/private/conversations');
        const data = await res.json();
        
        // Build list items from API
        let items = data.map(c => ({
            id: c.id,
            name: c.name,
            subtitle: (c.last_message || '').replace(/\*\*([^*]+)\*\*/g,'$1'),
            timestamp: c.timestamp,
            unread_count: c.unread_count || 0,
            last_message_id: c.last_message_id || 0
        }));
        
        // If there's a pinned target not in the list yet, prepend them
        if (pinnedPrivateTarget) {
            const alreadyIn = items.find(i => i.id == pinnedPrivateTarget.id);
            if (!alreadyIn) {
                items.unshift({ id: pinnedPrivateTarget.id, name: pinnedPrivateTarget.name, subtitle: 'Bắt đầu cuộc trò chuyện...', timestamp: '' });
            }
        }
        
        if (items.length === 0) {
            list.innerHTML = '<div class="text-center text-muted p-4 small">Chưa có tin nhắn riêng nào</div>';
            return;
        }
        
        const activeId = activeChatType === 'private' ? activeChatId : null;
        
        items.sort((a,b)=>Number(!a.unread_count)-Number(!b.unread_count)||b.last_message_id-a.last_message_id);
        list.innerHTML=items.map(c=>`<a href="#" class="chat-conversation ${activeId==c.id?'is-active':''} ${c.unread_count?'is-unread':''}" data-user-id="${c.id}" onclick="event.preventDefault();startPrivateChat(${c.id},${uiArgument(c.name)})"><span class="chat-conversation-main"><span class="chat-conversation-name">${uiText(c.name)}</span><span class="chat-conversation-preview">${uiText(c.subtitle)}</span></span><span class="chat-conversation-info"><time>${uiText(c.timestamp)}</time>${c.unread_count?`<span class="chat-unread-count" aria-label="${c.unread_count} tin nhắn chưa đọc">${c.unread_count}</span>`:''}</span></a>`).join('');

        
    } catch (err) {
        console.error(err);
    }
}

// (Private tab shown handler is integrated into initChatUI above)
window.fetchPrivateConversations = fetchPrivateConversations;
window.loadPrivateConversations = fetchPrivateConversations;
window.startPrivateChat = startPrivateChat;

