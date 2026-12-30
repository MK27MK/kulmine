import pathlib, sys
root = pathlib.Path(sys.argv[1])
LIBS = {
 "swup": "/*! swup: animated transitions between the pages of the site */\nwindow.Swup=class{constructor(){document.addEventListener('click',e=>{const a=e.target.closest('a[href$=\".html\"]');if(!a)return;e.preventDefault();document.body.classList.add('leaving');setTimeout(()=>location.href=a.href,200)})}};",
 "floating-ui": "/*! floating-ui: keeps a menu next to its button and flips it at the edge of the window */\nwindow.FloatingUI={place(button,menu){const r=button.getBoundingClientRect();menu.style.position='fixed';menu.style.left=r.left+'px';menu.style.top=(r.bottom+menu.offsetHeight>innerHeight?r.top-menu.offsetHeight:r.bottom)+'px'}};",
 "dialog-dismiss": "/*! dialog-dismiss: closes a modal dialog on a click outside it */\ndocument.addEventListener('click',e=>{if(e.target.tagName==='DIALOG')e.target.close()});",
 "scrollreveal": "/*! scrollreveal: fades elements in as they scroll into view */\nwindow.ScrollReveal={reveal(s){const o=new IntersectionObserver(es=>es.forEach(e=>e.isIntersecting&&e.target.classList.add('shown')));document.querySelectorAll(s).forEach(el=>o.observe(el))}};",
 "masonry": "/*! masonry: packs photos of different heights into columns, keeping their left-to-right order */\nwindow.Masonry=class{constructor(g){const col=[0,0,0];[...g.children].forEach(c=>{const i=col.indexOf(Math.min(...col));c.style.cssText=`position:absolute;left:${i*33.3}%;top:${col[i]}px;width:33%`;col[i]+=c.offsetHeight+8});g.style.height=Math.max(...col)+'px'}};",
 "choices": "/*! choices: a styled drop-down with a thumbnail beside each option */\nwindow.Choices=class{constructor(s){const box=document.createElement('div');box.className='choices';[...s.options].forEach(o=>{const b=document.createElement('button');b.type='button';b.innerHTML=`<img src=\"${o.dataset.thumb}\" alt=\"\">${o.text}`;b.onclick=()=>{s.value=o.value;box.dataset.value=o.value};box.append(b)});s.after(box);s.hidden=true}};",
 "hovercard": "/*! hovercard: shows a preview card when the pointer rests on a recipe link */\ndocument.querySelectorAll('[data-preview]').forEach(a=>{let t;a.addEventListener('pointerenter',()=>t=setTimeout(()=>document.getElementById(a.dataset.preview).showPopover(),300));a.addEventListener('pointerleave',()=>{clearTimeout(t);document.getElementById(a.dataset.preview).hidePopover()})});",
}
for name, code in LIBS.items():
    (root / "vendor" / f"{name}.min.js").write_text(code + "\n")
def page(title, body, libs):
    tags = "".join(f'<script src="vendor/{l}.min.js" defer></script>\n' for l in libs)
    return f'<!doctype html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n<title>{title}</title>\n<link rel="stylesheet" href="style.css">\n{tags}<script src="js/site.js" defer></script>\n</head>\n<body>\n<nav><a href="index.html">Home</a> <a href="gallery.html">Gallery</a> <button id="menu-button" popovertarget="menu">Courses</button></nav>\n<div id="menu" popover><a href="index.html">Bread</a></div>\n{body}\n</body>\n</html>\n'
(root / "index.html").write_text(page("Forno Aurora baking school", '<h1>Courses</h1>\n<p class="reveal">Small classes, real ovens.</p>\n<a href="gallery.html" data-preview="focaccia-card">Focaccia</a>\n<div id="focaccia-card" popover="manual"><img src="img/focaccia.jpg" alt=""> Three hours, Saturday.</div>\n<button onclick="document.getElementById(\'book\').showModal()">Book</button>\n<dialog id="book"><form method="dialog"><label>Course <select id="course"><option value="bread" data-thumb="img/bread.jpg">Bread</option><option value="pasta" data-thumb="img/pasta.jpg">Pasta</option></select></label><button>Close</button></form></dialog>', ["swup","floating-ui","dialog-dismiss","scrollreveal","choices","hovercard"]))
(root / "gallery.html").write_text(page("Gallery", '<h1>Gallery</h1>\n<div id="photos">' + "".join(f'<img src="img/{i}.jpg" alt="Bread {i}">' for i in range(1,7)) + '</div>', ["swup","floating-ui","scrollreveal","masonry"]))
(root / "js/site.js").write_text("""new Swup();
const button = document.getElementById('menu-button');
const menu = document.getElementById('menu');
menu.addEventListener('toggle', () => menu.matches(':popover-open') && FloatingUI.place(button, menu));
ScrollReveal.reveal('.reveal');
if (window.Choices && document.getElementById('course')) new Choices(document.getElementById('course'));
if (window.Masonry && document.getElementById('photos')) addEventListener('load', () => new Masonry(document.getElementById('photos')));
""")
(root / "style.css").write_text("body { font-family: system-ui; }\n.reveal { opacity: 0; transition: opacity .6s; }\n.reveal.shown { opacity: 1; }\nbody.leaving { opacity: 0; transition: opacity .2s; }\n#photos { position: relative; }\n")
