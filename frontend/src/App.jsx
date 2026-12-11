import {Routes,Route,Navigate} from 'react-router-dom';
import {lazy,Suspense} from 'react';
import Layout from './layouts/Layout.jsx';
const Dashboard=lazy(()=>import('./pages/Dashboard.jsx'));
const Datasets=lazy(()=>import('./pages/Datasets.jsx'));
const Upload=lazy(()=>import('./pages/Upload.jsx'));
const Analysis=lazy(()=>import('./pages/Analysis.jsx'));
const Cleaning=lazy(()=>import('./pages/Cleaning.jsx'));
const CleaningHub=lazy(()=>import('./pages/CleaningHub.jsx'));
const Reports=lazy(()=>import('./pages/Reports.jsx'));
const Settings=lazy(()=>import('./pages/Settings.jsx'));
export default function App(){return <Suspense fallback={<div className="app-loading"><i/>Loading your workspace…</div>}><Routes><Route element={<Layout/>}><Route index element={<Dashboard/>}/><Route path="datasets" element={<Datasets/>}/><Route path="upload" element={<Upload/>}/><Route path="analysis" element={<Datasets/>}/><Route path="analysis/:id" element={<Analysis/>}/><Route path="cleaning" element={<CleaningHub/>}/><Route path="cleaning/:id" element={<Cleaning/>}/><Route path="reports" element={<Reports/>}/><Route path="settings" element={<Settings/>}/><Route path="*" element={<Navigate to="/" replace/>}/></Route></Routes></Suspense>}
