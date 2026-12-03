'use strict';
const data = JSON.parse(document.getElementById('payload').textContent);
const el = id => document.getElementById(id);
let pageIndex = 0;
let markdownUrl;
el('title').textContent = data.source_name;
document.title = data.source_name + ' · Original & Markdown';
el('page-count').textContent = data.pages.length + (data.pages.length === 1 ? ' page' : ' pages');
for (const [index, page] of data.pages.entries()) {
  const option = document.createElement('option');
  option.value = index;
  option.textContent = page.number;
  el('page').append(option);
}
function showPage(index) {
  if (index < 0 || index >= data.pages.length) return;
  pageIndex = index;
  el('page').value = String(index);
  el('source').src = data.pages[index].image;
  el('source').alt = 'Original PDF page ' + data.pages[index].number;
  el('previous').disabled = index === 0;
  el('next').disabled = index === data.pages.length - 1;
  document.querySelector('.source-scroll').scrollTo(0, 0);
}
el('page').addEventListener('change', event => showPage(Number(event.target.value)));
el('previous').addEventListener('click', () => showPage(pageIndex - 1));
el('next').addEventListener('click', () => showPage(pageIndex + 1));
el('zoom').addEventListener('input', event => {
  el('image-wrap').style.width = event.target.value + '%';
  el('zoom-value').textContent = event.target.value + '%';
});
function showMarkdown() {
  const name = el('markdown-file').value;
  el('markdown').innerHTML = data.rendered_markdown[name];
  if (markdownUrl) URL.revokeObjectURL(markdownUrl);
  markdownUrl = URL.createObjectURL(new Blob([data.markdown[name]], {type: 'text/markdown;charset=utf-8'}));
  el('download').href = markdownUrl;
  el('download').download = name;
  document.querySelector('.markdown-scroll').scrollTo(0, 0);
}
el('markdown-file').addEventListener('change', showMarkdown);
showPage(0);
showMarkdown();
