// Keep the current topic in this page's URL so review reloads retain its workspace.
window.initLecturerProgress = function () {
    const page = document.getElementById('view-l-progress');
    const choice = document.getElementById('mentored-group-choice');
    if (!page || !choice) return;

    const groups = () => Array.from(page.querySelectorAll('details.mentored-group'));

    function syncSelection() {
        const selected = groups().find(group => group.open);
        choice.value = selected ? selected.id : '';
        const url = new URL(window.location.href);
        if (selected) url.searchParams.set('topic', selected.dataset.topicId);
        else url.searchParams.delete('topic');
        if (url.href !== window.location.href) {
            window.history.replaceState(window.history.state, '', url.href);
        }
    }

    function restoreSelection() {
        const topicId = new URL(window.location.href).searchParams.get('topic');
        const selected = groups().find(group => group.dataset.topicId === topicId);
        groups().forEach(group => { group.open = group === selected; });
        choice.value = selected ? selected.id : '';
    }

    if(!choice.dataset.liveBound){choice.dataset.liveBound='true';choice.addEventListener('change', () => {
        const selected = groups().find(group => group.id === choice.value);
        groups().forEach(group => { group.open = group === selected; });
        syncSelection();
        if (selected) selected.scrollIntoView({block: 'start', behavior: 'smooth'});
    });}

    groups().forEach(group => {
        if(group.dataset.liveBound)return;group.dataset.liveBound='true';
        group.addEventListener('toggle', () => {
            if (group.open) {
                groups().forEach(other => { if (other !== group) other.open = false; });
            }
            syncSelection();
        });
    });

    window.restoreLecturerTopicSelection=restoreSelection;
    restoreSelection();
};
window.addEventListener('popstate',()=>window.restoreLecturerTopicSelection?.());
window.initLecturerProgress();
