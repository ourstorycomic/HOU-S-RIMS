// The taxonomy is rendered from the same Python source used for mentor ranking.
window.researchDirectionMatches=function(field,interests){
    const normalize=value=>String(value || '').normalize('NFD').replace(/[\u0300-\u036f]/g,'').replace(/đ/g,'d').replace(/Đ/g,'D').toLowerCase().replace(/[^a-z0-9]+/g,' ').trim();
    const text=' '+normalize(Array.isArray(interests)?interests.join(' '):interests)+' ';
    const direction=window.RESEARCH_DIRECTION_ALIASES?.[field] || field;
    const keywords=window.RESEARCH_DIRECTION_KEYWORDS?.[direction] || [direction];
    return !field || field==='all' || keywords.some(word=>text.includes(' '+normalize(word)+' '));
};
