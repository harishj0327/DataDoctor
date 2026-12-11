import {NavLink,Outlet,useLocation} from 'react-router-dom';
import {Activity,Bell,ChartNoAxesCombined,ChevronDown,CircleHelp,Database,FileChartColumn,LayoutDashboard,Settings as SettingsIcon,Sparkles,Upload,WandSparkles,X,Menu} from 'lucide-react';
import {useState} from 'react';

const titleFor=path=>path.startsWith('/analysis')?'Analysis':path.startsWith('/cleaning')?'Data Cleaning':({'/':'Dashboard','/datasets':'Datasets','/upload':'Upload Dataset','/reports':'Reports','/settings':'Settings'}[path]||'Dashboard');
export default function Layout(){
  const [open,setOpen]=useState(false);const loc=useLocation();const title=titleFor(loc.pathname);
  const linkClass=({isActive})=>`nav-item ${isActive?'active':''}`;
  return <div className="app-shell">
    <aside className={`sidebar ${open?'sidebar-open':''}`}>
      <div className="brand"><div className="brand-mark"><Activity size={19}/></div><span>data<span className="brand-accent">doctor</span></span><button className="mobile-close" onClick={()=>setOpen(false)}><X size={18}/></button></div>
      <div className="workspace-label">WORKSPACE</div>
      <nav>
        <NavLink end to="/" className={linkClass} onClick={()=>setOpen(false)}><LayoutDashboard size={18}/><span>Dashboard</span></NavLink>
        <NavLink to="/datasets" className={({isActive})=>`nav-item ${isActive&&title==='Datasets'?'active':''}`} onClick={()=>setOpen(false)}><Database size={18}/><span>Datasets</span></NavLink>
        <NavLink to="/upload" className={linkClass} onClick={()=>setOpen(false)}><Upload size={18}/><span>Upload Dataset</span><span className="nav-plus">+</span></NavLink>
        <div className="workspace-label nav-section-label">INSIGHTS</div>
        <NavLink to="/analysis" className={linkClass} onClick={()=>setOpen(false)}><ChartNoAxesCombined size={18}/><span>Analysis</span></NavLink>
        <NavLink to="/reports" className={linkClass} onClick={()=>setOpen(false)}><FileChartColumn size={18}/><span>Reports</span></NavLink>
        <NavLink to="/cleaning" className={({isActive})=>`nav-item ${isActive||title==='Data Cleaning'?'active':''}`} onClick={()=>setOpen(false)}><WandSparkles size={18}/><span>Data Cleaning</span></NavLink>
        <div className="nav-section-spacer"/>
        <NavLink to="/settings" className={linkClass} onClick={()=>setOpen(false)}><SettingsIcon size={18}/><span>Settings</span></NavLink>
      </nav>
      <div className="sidebar-bottom"><div className="help-card"><div className="help-icon"><CircleHelp size={17}/></div><div><b>Need a hand?</b><span>Visit our help center</span></div><ChevronDown size={15}/></div><div className="user-card"><div className="avatar">JD</div><div className="user-meta"><b>Jordan Davis</b><span>Free workspace</span></div><ChevronDown size={15}/></div></div>
    </aside>
    <main className="main-area"><header className="topbar"><button className="menu-toggle" onClick={()=>setOpen(true)}><Menu size={19}/></button><div className="breadcrumb">Workspace <span>/</span> <b>{title}</b></div><div className="top-actions"><div className="global-search"><Sparkles size={15}/><input placeholder="Search datasets..." onKeyDown={e=>{if(e.key==='Enter')location.href='/datasets?search='+encodeURIComponent(e.target.value)}}/><kbd>⌘ K</kbd></div><button className="icon-button notification" aria-label="Notifications"><Bell size={18}/><i/></button><div className="top-avatar">JD</div></div></header><div className="page-content"><Outlet/></div><footer className="footer"><span>© {new Date().getFullYear()} DataDoctor</span><span>Built for better data <span className="footer-heart">✦</span></span></footer></main>
    {open&&<button aria-label="Close navigation" className="mobile-scrim" onClick={()=>setOpen(false)}/>}
  </div>
}
