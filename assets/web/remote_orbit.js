/* Orbit presentation owns its shell; the same live controls and handlers are
   mounted into exactly one shell. No cloned IDs, no re-subscription, no
   duplicate device commands. The SILK stylesheets never style Orbit. */
let orbitShell=null;
function setOrbitLayout(enabled){
    const header=document.getElementById('remoteHeader'), top=header.querySelector('.top');
    const nav=header.querySelector('.nav'),brand=header.querySelector('.brand'),room=header.querySelector('.room'),right=header.querySelector('.right');
    const shell=document.getElementById('shell'), footer=document.getElementById('remoteFooter'), section=document.getElementById('sectionName');
    if(enabled&&!orbitShell){
        const frame=document.createElement('div');frame.className='orbit-workspace';
        const bar=document.createElement('div');bar.className='orbit-command';
        const navzone=document.createElement('div');navzone.className='orbit-navigation';
        const content=document.createElement('div');content.className='orbit-content';
        header.before(frame);frame.append(header,content);header.append(bar,navzone);bar.append(brand,room,right);if(section)bar.append(section);navzone.append(nav);
        top.hidden=true;content.append(shell,footer);orbitShell=frame;
    }else if(!enabled&&orbitShell){
        if(section)brand.append(section);top.append(brand,nav,room,right);top.hidden=false;
        orbitShell.before(header,shell,footer);header.querySelector('.orbit-command').remove();header.querySelector('.orbit-navigation').remove();orbitShell.remove();orbitShell=null;
    }
    document.getElementById('silkStyles').media=enabled?'not all':'all';
    document.getElementById('silkRoomStyles').media=enabled?'not all':'all';
    document.getElementById('orbitStyles').media=enabled?'all':'not all';
}
