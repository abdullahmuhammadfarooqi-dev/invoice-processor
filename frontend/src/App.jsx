import React, { useState, useEffect } from 'react';

const API_BASE_URL = 'http://127.0.0.1:8000';

export default function App() {
  const [invoices, setInvoices] = useState([]);
  const [pendingActions, setPendingActions] = useState([]);
  const [allActions, setAllActions] = useState([]);
  const [selectedInvoice, setSelectedInvoice] = useState(null);

  const [loadingInvoices, setLoadingInvoices] = useState(true);
  const [loadingActions, setLoadingActions] = useState(true);
  const [processingActionId, setProcessingActionId] = useState(null);
  const [error, setError] = useState(null);
  const [successMessage, setSuccessMessage] = useState(null);

  // --- INGESTION HUB STATE ---
  const [isUploadOpen, setIsUploadOpen] = useState(false);
  const [uploadTab, setUploadTab] = useState('form');
  const [isUploading, setIsUploading] = useState(false);
  const [formVendor, setFormVendor] = useState('');
  const [formDate, setFormDate] = useState('');
  const [formTaxRate, setFormTaxRate] = useState('');
  const [formTax, setFormTax] = useState(0);
  const [formLineItems, setFormLineItems] = useState([{ description: '', unit_price: 0, quantity: 1 }]);
  const [invoiceJson, setInvoiceJson] = useState('');

  // File & Bulk Preview State
  const [selectedFile, setSelectedFile] = useState(null);
  const [bulkPreviewData, setBulkPreviewData] = useState(null);
  const [wasStructured, setWasStructured] = useState(true);

  // --- EDIT INVOICE MODAL STATE ---
  const [isEditModalOpen, setIsEditModalOpen] = useState(false);
  const [isUpdating, setIsUpdating] = useState(false);
  const [editTaxRate, setEditTaxRate] = useState('');
  const [editFormData, setEditFormData] = useState({ id: null, vendor_name: '', due_date: '', listed_total: 0, tax: 0, line_items: [] });

  // --- ACTION CENTER & ROLLBACK STATE ---
  const [actionTab, setActionTab] = useState('pending');
  const [isRollbackModalOpen, setIsRollbackModalOpen] = useState(false);
  const [rollbackData, setRollbackData] = useState({ actionId: null, reason: 'Incorrect Policy Applied', message: '' });

  // --- POLICY SETTINGS STATE ---
  const [isPolicyModalOpen, setIsPolicyModalOpen] = useState(false);
  const [newPolicyText, setNewPolicyText] = useState('');
  const [isAddingPolicy, setIsAddingPolicy] = useState(false);

  // --- CHAT STATE & MEMORY ---
  const [isChatOpen, setIsChatOpen] = useState(false);
  const [chatQuery, setChatQuery] = useState('');
  const [chatHistory, setChatHistory] = useState([{ role: 'agent', text: 'Hello! Ask me any compliance or policy questions.' }]);
  const [isChatting, setIsChatting] = useState(false);
  const [sessionId] = useState(() => Math.random().toString(36).substring(2, 15));

  // --- DATA FETCHING ---
  const fetchInvoices = async () => {
    try {
      setLoadingInvoices(true);
      const res = await fetch(`${API_BASE_URL}/invoices`);
      if (!res.ok) throw new Error(`Failed to fetch invoices: HTTP ${res.status}`);
      const data = await res.json();
      setInvoices(data.invoices || []);
    } catch (err) { setError(err.message); }
    finally { setLoadingInvoices(false); }
  };

  const fetchPendingActions = async () => {
    try {
      setLoadingActions(true);
      const res = await fetch(`${API_BASE_URL}/actions?status=pending`);
      if (!res.ok) throw new Error(`Failed to fetch pending actions: HTTP ${res.status}`);
      const data = await res.json();
      setPendingActions(data.actions || []);
    } catch (err) { setError(err.message); }
    finally { setLoadingActions(false); }
  };

  const fetchAllActions = async () => {
    try {
      const [sentRes, rejectedRes] = await Promise.all([
        fetch(`${API_BASE_URL}/actions?status=sent`),
        fetch(`${API_BASE_URL}/actions?status=rejected`)
      ]);
      const sentData = sentRes.ok ? await sentRes.json() : { actions: [] };
      const rejectedData = rejectedRes.ok ? await rejectedRes.json() : { actions: [] };
      setAllActions([...(sentData.actions || []), ...(rejectedData.actions || [])]);
    } catch (err) { console.error("Error fetching actions:", err); }
  };

  useEffect(() => {
    fetchInvoices();
    fetchPendingActions();
    fetchAllActions();
  }, []);

  // --- CRUD: DELETE INVOICE ---
  const handleDeleteInvoice = async (invoiceId) => {
    const isConfirmed = window.confirm(`Are you sure you want to completely delete Invoice #${invoiceId}? This action cannot be undone.`);
    if (!isConfirmed) return;
    try {
      setError(null); setSuccessMessage(null);
      const res = await fetch(`${API_BASE_URL}/api/invoices/${invoiceId}`, { method: 'DELETE' });
      if (!res.ok) throw new Error(`Delete failed: HTTP ${res.status}`);
      const data = await res.json();
      setSuccessMessage(data.message);
      if (selectedInvoice?.id === invoiceId) setSelectedInvoice(null);
      await Promise.all([fetchInvoices(), fetchPendingActions(), fetchAllActions()]);
    } catch (err) { setError(`Failed to delete: ${err.message}`); }
  };

  // --- CRUD: EDIT MODAL LOGIC ---
  const openEditModal = (inv) => {
    setEditTaxRate('');
    setEditFormData({
      id: inv.id, vendor_name: inv.vendor_name, due_date: inv.due_date || '', listed_total: inv.listed_total || 0, tax: 0,
      line_items: [{ description: 'Original Processed Value', unit_price: inv.calculated_total || 0, quantity: 1 }]
    });
    setIsEditModalOpen(true);
  };

  const editCalculatedSubtotal = editFormData.line_items.reduce((acc, item) => acc + (item.unit_price * item.quantity), 0);
  const editCalculatedTotal = editCalculatedSubtotal + Number(editFormData.tax);

  useEffect(() => {
    if (editTaxRate !== '') {
      const rate = parseFloat(editTaxRate);
      if (!isNaN(rate)) {
        setEditFormData(prev => ({ ...prev, tax: (editCalculatedSubtotal * (rate / 100)).toFixed(2) }));
      }
    }
  }, [editCalculatedSubtotal]);

  const handleEditTaxRateChange = (e) => {
    const val = e.target.value;
    setEditTaxRate(val);
    const rate = parseFloat(val);
    if (!isNaN(rate)) {
      setEditFormData({ ...editFormData, tax: (editCalculatedSubtotal * (rate / 100)).toFixed(2) });
    } else {
      setEditFormData({ ...editFormData, tax: 0 });
    }
  };

  const handleEditTaxChange = (e) => {
    const val = e.target.value;
    setEditFormData({ ...editFormData, tax: val });
    const taxAmt = parseFloat(val);
    if (!isNaN(taxAmt) && editCalculatedSubtotal > 0) {
      setEditTaxRate(((taxAmt / editCalculatedSubtotal) * 100).toFixed(2));
    } else {
      setEditTaxRate('');
    }
  };

  const handleEditAddItem = () => setEditFormData({ ...editFormData, line_items: [...editFormData.line_items, { description: '', unit_price: 0, quantity: 1 }] });
  const handleEditRemoveItem = (index) => {
    const newItems = editFormData.line_items.filter((_, i) => i !== index);
    setEditFormData({ ...editFormData, line_items: newItems.length ? newItems : [{ description: '', unit_price: 0, quantity: 1 }] });
  };
  const handleEditItemChange = (index, field, value) => {
    const newItems = [...editFormData.line_items];
    newItems[index][field] = field === 'description' ? value : Number(value);
    setEditFormData({ ...editFormData, line_items: newItems });
  };

  const handleEditSubmit = async (e) => {
    e.preventDefault();
    setIsUpdating(true); setError(null); setSuccessMessage(null);
    try {
      const res = await fetch(`${API_BASE_URL}/api/invoices/${editFormData.id}`, {
        method: 'PUT', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          vendor_name: editFormData.vendor_name,
          due_date: editFormData.due_date,
          listed_total: Number(editFormData.listed_total),
          calculated_total: editCalculatedTotal,
          tax: Number(editFormData.tax),
          line_items: editFormData.line_items
        })
      });
      if (!res.ok) {
        const errorData = await res.json();
        throw new Error(`Update failed: ${errorData.detail || res.status}`);
      }
      const data = await res.json();
      setSuccessMessage(data.message);
      setIsEditModalOpen(false);
      await Promise.all([fetchInvoices(), fetchPendingActions(), fetchAllActions()]);
      setSelectedInvoice(null);
    } catch (err) { setError(`Failed to update: ${err.message}`); }
    finally { setIsUpdating(false); }
  };

  // --- ACTIONS: APPROVE / REJECT / ROLLBACK ---
  const handleApprove = async (actionId) => {
    try {
      setProcessingActionId(actionId); setError(null); setSuccessMessage(null);
      const res = await fetch(`${API_BASE_URL}/actions/${actionId}/approve`, { method: 'POST' });
      if (!res.ok) throw new Error(`Approve failed: HTTP ${res.status}`);
      setSuccessMessage(`Action ${actionId} approved successfully.`);
      await Promise.all([fetchInvoices(), fetchPendingActions(), fetchAllActions()]);
      setSelectedInvoice(null);
    } catch (err) { setError(err.message); }
    finally { setProcessingActionId(null); }
  };

  const handleReject = async (actionId) => {
    try {
      setProcessingActionId(actionId); setError(null); setSuccessMessage(null);
      const res = await fetch(`${API_BASE_URL}/actions/${actionId}/reject`, { method: 'POST' });
      if (!res.ok) throw new Error(`Reject failed: HTTP ${res.status}`);
      setSuccessMessage(`Action ${actionId} rejected successfully.`);
      await Promise.all([fetchInvoices(), fetchPendingActions(), fetchAllActions()]);
      setSelectedInvoice(null);
    } catch (err) { setError(err.message); }
    finally { setProcessingActionId(null); }
  };

  const openRollbackModal = (actionId) => {
    setRollbackData({ actionId, reason: 'Incorrect Policy Applied', message: '' });
    setIsRollbackModalOpen(true);
  };

  const handleRollbackSubmit = async (e) => {
    e.preventDefault();
    const isConfirmed = window.confirm("Are you sure you want to unapprove and rollback this transaction?");
    if (!isConfirmed) return;

    setIsUpdating(true); setError(null); setSuccessMessage(null);
    try {
      const res = await fetch(`${API_BASE_URL}/actions/${rollbackData.actionId}/rollback`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ reason: rollbackData.reason, message: rollbackData.message })
      });
      if (!res.ok) throw new Error(`Rollback failed: HTTP ${res.status}`);
      const data = await res.json();
      setSuccessMessage(data.message);
      setIsRollbackModalOpen(false);
      await Promise.all([fetchInvoices(), fetchPendingActions(), fetchAllActions()]);
      setActionTab('pending');
      setSelectedInvoice(null);
    } catch (err) { setError(err.message); }
    finally { setIsUpdating(false); }
  };

  // --- CUSTOM POLICY SUBMIT HANDLER ---
  const handlePolicySubmit = async (e) => {
    e.preventDefault();
    if (!newPolicyText.trim()) return;
    setIsAddingPolicy(true);
    setError(null); setSuccessMessage(null);
    try {
      const res = await fetch(`${API_BASE_URL}/api/policies`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ content: newPolicyText })
      });
      if (!res.ok) throw new Error(`Failed to add policy: HTTP ${res.status}`);
      const data = await res.json();
      setSuccessMessage(data.message);
      setIsPolicyModalOpen(false);
      setNewPolicyText('');
    } catch (err) {
      setError(err.message);
    } finally {
      setIsAddingPolicy(false);
    }
  };

  // --- INGESTION FORM HANDLERS ---
  const calculatedSubtotal = formLineItems.reduce((acc, item) => acc + (item.unit_price * item.quantity), 0);
  const calculatedTotal = calculatedSubtotal + Number(formTax);

  useEffect(() => {
    if (formTaxRate !== '') {
      const rate = parseFloat(formTaxRate);
      if (!isNaN(rate)) {
        setFormTax((calculatedSubtotal * (rate / 100)).toFixed(2));
      }
    }
  }, [calculatedSubtotal]);

  const handleFormTaxRateChange = (e) => {
    const val = e.target.value;
    setFormTaxRate(val);
    const rate = parseFloat(val);
    if (!isNaN(rate)) {
      setFormTax((calculatedSubtotal * (rate / 100)).toFixed(2));
    } else {
      setFormTax('');
    }
  };

  const handleFormTaxChange = (e) => {
    const val = e.target.value;
    setFormTax(val);
    const taxAmt = parseFloat(val);
    if (!isNaN(taxAmt) && calculatedSubtotal > 0) {
      setFormTaxRate(((taxAmt / calculatedSubtotal) * 100).toFixed(2));
    } else {
      setFormTaxRate('');
    }
  };

  const handleAddLineItem = () => setFormLineItems([...formLineItems, { description: '', unit_price: 0, quantity: 1 }]);
  const handleRemoveLineItem = (index) => {
    const newItems = formLineItems.filter((_, i) => i !== index);
    setFormLineItems(newItems.length ? newItems : [{ description: '', unit_price: 0, quantity: 1 }]);
  };
  const handleLineItemChange = (index, field, value) => {
    const newItems = [...formLineItems];
    newItems[index][field] = field === 'description' ? value : Number(value);
    setFormLineItems(newItems);
  };

  const submitToPipeline = async (payload) => {
    setIsUploading(true); setError(null); setSuccessMessage(null);
    try {
      const res = await fetch(`${API_BASE_URL}/api/process-invoice`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload)
      });
      if (res.ok) {
        setIsUploadOpen(false); setSuccessMessage('Invoice successfully submitted to the pipeline!');
        await Promise.all([fetchInvoices(), fetchPendingActions(), fetchAllActions()]);
      } else { setError(`Server rejected the payload: HTTP ${res.status}`); }
    } catch (err) { setError(`Submission failed: ${err.message}`); }
    finally { setIsUploading(false); }
  };

  // --- PREVIEW HANDLERS ---
  const handlePreviewChange = (index, field, value) => {
    const newData = [...bulkPreviewData];
    if (field === 'description' || field === 'unit_price' || field === 'quantity') {
      if (!newData[index].line_items[0]) newData[index].line_items[0] = {};
      newData[index].line_items[0][field] = value;
    } else {
      newData[index][field] = value;
    }
    setBulkPreviewData(newData);
  };

  const handlePreviewDelete = (index) => {
    const newData = bulkPreviewData.filter((_, i) => i !== index);
    setBulkPreviewData(newData);
  };

  const handleUploadSubmit = () => {
    if (uploadTab === 'json') {
      try { submitToPipeline(JSON.parse(invoiceJson)); }
      catch (err) { setError('Invalid JSON format.'); }
    } else if (uploadTab === 'form') {
      if (!formVendor || !formDate) return setError('Vendor and Due Date are required.');
      submitToPipeline({ vendor: formVendor, due_date: formDate, line_items: formLineItems, subtotal: calculatedSubtotal, tax: Number(formTax), total: calculatedTotal });
    } else if (uploadTab === 'file') {

      if (!bulkPreviewData) {
        if (!selectedFile) return setError('Please select a file to upload.');
        const previewFile = async () => {
          setIsUploading(true); setError(null); setSuccessMessage(null);
          const formData = new FormData(); formData.append('file', selectedFile);
          try {
            const res = await fetch(`${API_BASE_URL}/api/preview-bulk`, { method: 'POST', body: formData });
            if (res.ok) {
              const data = await res.json();
              setBulkPreviewData(data.data);
              setWasStructured(data.was_structured);
            } else { const errData = await res.json(); setError(`Server rejected the file: ${errData.detail || res.status}`); }
          } catch (err) { setError(`Preview failed: ${err.message}`); }
          finally { setIsUploading(false); }
        };
        previewFile();
      } else {
        const processBulk = async () => {
          setIsUploading(true); setError(null); setSuccessMessage(null);

          const sanitizedPayloads = bulkPreviewData.map(row => {
            const safeVendor = row.vendor || "null";
            const safeDate = row.due_date?.split(' ')[0] || "null";
            const safeDesc = row.line_items[0]?.description || "null";
            const safePrice = Number(row.line_items[0]?.unit_price) || 0;
            const safeQty = Number(row.line_items[0]?.quantity) || 0;
            const safeTax = Number(row.tax) || 0;
            const safeTotal = Number(row.total) || 0;

            return {
              vendor: safeVendor,
              due_date: safeDate,
              line_items: [{ description: safeDesc, unit_price: safePrice, quantity: safeQty }],
              subtotal: safePrice * safeQty,
              tax: safeTax,
              total: safeTotal
            };
          });

          try {
            const res = await fetch(`${API_BASE_URL}/api/process-bulk`, {
              method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(sanitizedPayloads)
            });
            if (res.ok) {
              const data = await res.json();
              setIsUploadOpen(false); setSuccessMessage(data.message || 'Bulk upload processed successfully!');
              setSelectedFile(null); setBulkPreviewData(null);
              await Promise.all([fetchInvoices(), fetchPendingActions(), fetchAllActions()]);
            } else { const errData = await res.json(); setError(`Server rejected the data: ${errData.detail || res.status}`); }
          } catch (err) { setError(`Processing failed: ${err.message}`); }
          finally { setIsUploading(false); }
        };
        processBulk();
      }
    }
  };

  // --- CHAT HANDLER ---
  const handleAskCompliance = async () => {
    if (!chatQuery.trim()) return;
    const newHistory = [...chatHistory, { role: 'user', text: chatQuery }];
    setChatHistory(newHistory); setChatQuery(''); setIsChatting(true);
    try {
      const res = await fetch(`${API_BASE_URL}/ask`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ question: chatQuery, session_id: sessionId })
      });
      if (!res.ok) throw new Error(`HTTP Error ${res.status}`);
      const data = await res.json();
      setChatHistory([...newHistory, { role: 'agent', text: data.answer || "No response received." }]);
    } catch (err) { setChatHistory([...newHistory, { role: 'agent', text: 'Error connecting to RAG agent.' }]); }
    finally { setIsChatting(false); }
  };

  const getPolicyAnalysis = (invoiceId) => {
    const pendingMatch = pendingActions.find(a => a.invoice_id === invoiceId);
    if (pendingMatch) return { decision: pendingMatch.payload?.agent_decision || "No decision detail found.", status: "Pending Human Review" };
    const historyMatch = allActions.find(a => a.invoice_id === invoiceId);
    if (historyMatch) return { decision: historyMatch.payload?.agent_decision || "No decision detail found.", status: historyMatch.status.toUpperCase() };
    return null;
  };

  const displayActions = actionTab === 'pending' ? pendingActions : allActions.filter(a => a.status === 'sent');

  return (
    <div className="min-h-screen bg-slate-900 text-slate-100 font-sans relative">
      <header className="border-b border-slate-800 bg-slate-950 px-6 py-4 shadow-lg">
        <div className="max-w-7xl mx-auto flex justify-between items-center">
          <div className="flex items-center gap-3">
            <div className="h-8 w-8 rounded bg-emerald-500 flex items-center justify-center font-bold text-slate-950">M</div>
            <h1 className="text-xl font-bold tracking-tight">METRO Pakistan <span className="text-emerald-400 font-normal">Compliance Hub</span></h1>
          </div>
          <div className="flex items-center gap-4 text-sm text-slate-400">
            <span>Server: <span className="text-emerald-400 font-mono">127.0.0.1:8000</span></span>

            {/* NEW POLICY SETTINGS BUTTON */}
            <button onClick={() => setIsPolicyModalOpen(true)} className="px-3 py-1 bg-slate-800 hover:bg-slate-700 text-slate-200 border border-slate-700 rounded transition-colors text-xs font-semibold">
              ⚙️ Policy Rules
            </button>

            <button onClick={() => setIsUploadOpen(true)} className="px-3 py-1 bg-slate-800 hover:bg-slate-700 text-slate-200 border border-slate-700 rounded transition-colors text-xs font-semibold">
              + Data Ingestion
            </button>
            <button onClick={() => { fetchInvoices(); fetchPendingActions(); fetchAllActions(); }} className="px-3 py-1 bg-emerald-900/40 hover:bg-emerald-800/60 text-emerald-300 border border-emerald-800 rounded transition-colors text-xs">
              Refresh Data
            </button>
          </div>
        </div>
      </header>

      <main className="max-w-7xl mx-auto px-6 py-8">
        {error && (
          <div className="mb-6 p-4 bg-red-950/60 border border-red-800/80 rounded-lg text-red-200 flex justify-between items-center z-10 relative">
            <span><strong>Error:</strong> {error}</span>
            <button onClick={() => setError(null)} className="text-red-400 hover:text-red-200">✕</button>
          </div>
        )}
        {successMessage && (
          <div className="mb-6 p-4 bg-emerald-950/60 border border-emerald-800/80 rounded-lg text-emerald-200 flex justify-between items-center z-10 relative">
            <span><strong>Success:</strong> {successMessage}</span>
            <button onClick={() => setSuccessMessage(null)} className="text-emerald-400 hover:text-emerald-200">✕</button>
          </div>
        )}

        <div className="grid grid-cols-1 lg:grid-cols-12 gap-8">

          {/* COLUMN 1: Processed Invoices */}
          <section className="lg:col-span-4 bg-slate-950 border border-slate-800 rounded-xl p-6 shadow-sm">
            <h2 className="text-lg font-semibold mb-4 text-slate-200 border-b border-slate-800 pb-2">Processed Invoices</h2>
            {loadingInvoices ? (
              <div className="flex flex-col items-center justify-center py-12 text-slate-400 gap-3">
                <div className="w-6 h-6 border-2 border-emerald-400 border-t-transparent rounded-full animate-spin"></div>
              </div>
            ) : invoices.length === 0 ? (
              <div className="text-center py-12 text-slate-500"><p>No processed invoices found.</p></div>
            ) : (
              <div className="space-y-3 overflow-y-auto max-h-[600px] pr-2">
                {invoices.map((inv) => (
                  <div key={inv.id} onClick={() => setSelectedInvoice(inv)} className={`p-4 rounded-lg cursor-pointer border transition-all ${selectedInvoice?.id === inv.id ? 'bg-slate-800/80 border-emerald-500/80 shadow-md shadow-emerald-950/10' : 'bg-slate-900 border-slate-800/60 hover:bg-slate-800/40 hover:border-slate-700'}`}>
                    <div className="flex justify-between items-start mb-2">
                      <h3 className="font-semibold text-slate-100 truncate max-w-[150px]">{inv.vendor_name}</h3>
                      <span className="text-xs text-slate-400 font-mono">#{inv.id}</span>
                    </div>
                    <div className="flex justify-between items-center text-xs text-slate-400 mb-3">
                      <span>Due: {inv.due_date || 'N/A'}</span>
                      <span className="font-medium text-slate-200">${inv.listed_total?.toFixed(2)}</span>
                    </div>
                    <div className="flex justify-between items-center">
                      <span className={`px-2 py-0.5 rounded text-[10px] font-semibold ${inv.math_valid ? 'bg-emerald-950 text-emerald-400 border border-emerald-900/60' : 'bg-red-950 text-red-400 border border-red-900/60'}`}>
                        {inv.math_valid ? 'Math Valid' : 'Math Error'}
                      </span>
                      <div className="flex gap-2">
                        <button onClick={(e) => { e.stopPropagation(); openEditModal(inv); }} className="px-2 py-0.5 text-[10px] bg-slate-800 hover:bg-slate-700 text-blue-400 border border-slate-700 rounded transition-colors">Edit</button>
                        <button onClick={(e) => { e.stopPropagation(); handleDeleteInvoice(inv.id); }} className="px-2 py-0.5 text-[10px] bg-slate-800 hover:bg-red-950/80 text-red-400 border border-slate-700 rounded transition-colors">Delete</button>
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </section>

          {/* COLUMN 2: Details Section */}
          <section className="lg:col-span-5 bg-slate-950 border border-slate-800 rounded-xl p-6 shadow-sm flex flex-col">
            <h2 className="text-lg font-semibold mb-4 text-slate-200 border-b border-slate-800 pb-2">Compliance Detail</h2>
            {!selectedInvoice ? (
              <div className="flex-1 flex flex-col items-center justify-center text-slate-500 py-16 text-center">
                <div className="h-12 w-12 rounded-full border border-dashed border-slate-800 flex items-center justify-center text-xl mb-3">🔍</div>
                <p>Select an invoice from the list to inspect compliance notes and math totals.</p>
              </div>
            ) : (
              <div className="space-y-6 flex-1 flex flex-col">
                <div className="bg-slate-900 border border-slate-800/80 rounded-lg p-5">
                  <div className="flex justify-between items-center mb-4">
                    <h3 className="font-bold text-slate-100 text-base">{selectedInvoice.vendor_name}</h3>
                    <span className="text-xs text-slate-400 font-mono bg-slate-950 px-2 py-1 rounded">Invoice ID: {selectedInvoice.id}</span>
                  </div>
                  <div className="grid grid-cols-2 gap-y-4 gap-x-2 text-xs">
                    <div><span className="text-slate-500 block mb-0.5">Due Date</span><span className="text-slate-200 font-semibold">{selectedInvoice.due_date || 'N/A'}</span></div>
                    <div><span className="text-slate-500 block mb-0.5">Math Audit</span><span className={`font-semibold ${selectedInvoice.math_valid ? 'text-emerald-400' : 'text-red-400'}`}>{selectedInvoice.math_valid ? 'Passed' : 'Failed'}</span></div>
                    <div><span className="text-slate-500 block mb-0.5">Listed Total</span><span className="text-slate-200 font-mono font-semibold">${selectedInvoice.listed_total?.toFixed(2)}</span></div>
                    <div><span className="text-slate-500 block mb-0.5">Calculated Total</span><span className="text-slate-200 font-mono font-semibold">${selectedInvoice.calculated_total?.toFixed(2)}</span></div>
                  </div>
                </div>
                <div className="flex-1 flex flex-col">
                  <h4 className="text-sm font-semibold text-slate-300 mb-2">Agent Policy Analysis</h4>
                  {(() => {
                    const audit = getPolicyAnalysis(selectedInvoice.id);
                    if (!audit) return <div className="p-4 bg-slate-900/60 border border-slate-800/60 rounded-lg text-slate-500 text-xs italic flex-1 flex items-center justify-center">No policy compliance notes logged for this invoice.</div>;
                    return (
                      <div className="flex-1 flex flex-col gap-3">
                        <div className="flex justify-between items-center text-xs">
                          <span className="text-slate-400">Flow State:</span>
                          <span className={`px-2 py-0.5 rounded-full font-bold text-[10px] ${audit.status === 'PENDING HUMAN REVIEW' ? 'bg-amber-950/80 text-amber-400 border border-amber-900/55' : 'bg-emerald-950/85 text-emerald-400 border border-emerald-900/55'}`}>{audit.status}</span>
                        </div>
                        <div className="bg-slate-950 border border-slate-800/60 rounded-lg p-4 font-mono text-xs text-slate-300 whitespace-pre-wrap flex-1 overflow-y-auto max-h-[300px]">{audit.decision}</div>
                      </div>
                    );
                  })()}
                </div>
              </div>
            )}
          </section>

          {/* COLUMN 3: Action Center */}
          <section className="lg:col-span-3 bg-slate-950 border border-slate-800 rounded-xl p-6 shadow-sm">
            <div className="flex justify-between items-center mb-4 border-b border-slate-800 pb-2">
              <h2 className="text-lg font-semibold text-slate-200">Action Center</h2>
              <div className="flex gap-2 text-xs font-semibold">
                <button onClick={() => setActionTab('pending')} className={`px-2 py-1 rounded transition-colors ${actionTab === 'pending' ? 'bg-emerald-900/60 text-emerald-400' : 'text-slate-500 hover:text-slate-300'}`}>Pending</button>
                <button onClick={() => setActionTab('approved')} className={`px-2 py-1 rounded transition-colors ${actionTab === 'approved' ? 'bg-emerald-900/60 text-emerald-400' : 'text-slate-500 hover:text-slate-300'}`}>Approved</button>
              </div>
            </div>

            {loadingActions ? (
              <div className="flex flex-col items-center justify-center py-12 text-slate-400 gap-3"><div className="w-6 h-6 border-2 border-emerald-400 border-t-transparent rounded-full animate-spin"></div></div>
            ) : displayActions.length === 0 ? (
              <div className="text-center py-12 bg-slate-900/30 border border-dashed border-slate-800 rounded-lg text-slate-500"><div className="text-2xl mb-1">🎉</div><p className="text-xs">No records found here.</p></div>
            ) : (
              <div className="space-y-4 max-h-[600px] overflow-y-auto pr-1">
                {displayActions.map((action) => (
                  <div key={action.id} className="bg-slate-900 border border-slate-800 rounded-lg p-4 space-y-3">
                    <div className="flex justify-between items-center text-xs">
                      <span className="text-slate-400 font-mono">Invoice #{action.invoice_id}</span>
                      <span className={`px-1.5 py-0.5 rounded text-[9px] border ${action.status === 'sent' ? 'bg-emerald-950 text-emerald-400 border-emerald-900/60' : 'bg-indigo-950 text-indigo-400 border-indigo-900/60'}`}>{action.status.toUpperCase()}</span>
                    </div>
                    <div className="text-xs text-slate-300 bg-slate-950 p-2.5 rounded border border-slate-800/40 max-h-[120px] overflow-y-auto font-mono whitespace-pre-wrap">
                      {action.payload?.agent_decision || 'No payload decision logged.'}
                    </div>

                    {actionTab === 'pending' ? (
                      <div className="flex gap-2 pt-1">
                        <button disabled={processingActionId === action.id} onClick={() => handleApprove(action.id)} className="flex-1 py-1.5 bg-emerald-600 hover:bg-emerald-500 disabled:bg-emerald-800/50 text-slate-950 font-bold rounded text-xs transition-colors flex items-center justify-center">Approve</button>
                        <button disabled={processingActionId === action.id} onClick={() => handleReject(action.id)} className="flex-1 py-1.5 bg-red-600 hover:bg-red-500 disabled:bg-red-800/50 text-slate-200 font-bold rounded text-xs border border-red-700/60 transition-colors flex items-center justify-center">Reject</button>
                      </div>
                    ) : (
                      <div className="flex gap-2 pt-1">
                        <button onClick={() => openRollbackModal(action.id)} className="flex-1 py-1.5 bg-amber-600 hover:bg-amber-500 text-slate-950 font-bold rounded text-xs transition-colors flex items-center justify-center">Rollback Transaction</button>
                      </div>
                    )}
                  </div>
                ))}
              </div>
            )}
          </section>
        </div>
      </main>

      {/* ========================================================= */}
      {/* CUSTOM POLICY SETTINGS MODAL */}
      {/* ========================================================= */}
      {isPolicyModalOpen && (
        <div className="fixed inset-0 bg-black/80 backdrop-blur-sm flex items-center justify-center z-50 p-4">
          <div className="bg-slate-950 border border-slate-700 rounded-xl w-full max-w-lg shadow-2xl flex flex-col">
            <div className="border-b border-slate-800 p-6 flex justify-between items-center">
              <h2 className="text-xl font-bold text-slate-200">Inject Custom Policy Rule</h2>
              <button onClick={() => setIsPolicyModalOpen(false)} className="text-slate-400 hover:text-white text-2xl leading-none">&times;</button>
            </div>
            <form onSubmit={handlePolicySubmit} className="p-6 space-y-4 bg-slate-900/50">
              <div>
                <label className="block text-xs text-slate-400 mb-1">New Compliance Rule</label>
                <textarea
                  required
                  value={newPolicyText}
                  onChange={(e) => setNewPolicyText(e.target.value)}
                  placeholder="e.g., The maximum allowed spend for software subscriptions is $500 per month."
                  className="w-full bg-slate-900 border border-slate-700 rounded p-2 text-sm focus:border-emerald-500 outline-none text-slate-200 min-h-[120px]"
                ></textarea>
                <p className="text-[10px] text-slate-500 mt-2">
                  This text will be instantly vectorized and appended to the AI knowledge base.
                </p>
              </div>
              <div className="pt-4 border-t border-slate-800 flex justify-end gap-3 mt-2">
                <button type="button" onClick={() => setIsPolicyModalOpen(false)} className="px-4 py-2 bg-slate-800 text-slate-300 rounded text-sm hover:bg-slate-700">Cancel</button>
                <button type="submit" disabled={isAddingPolicy || !newPolicyText.trim()} className="px-6 py-2 bg-emerald-600 text-slate-950 font-bold rounded text-sm hover:bg-emerald-500 disabled:opacity-50">
                  {isAddingPolicy ? 'Injecting...' : 'Add Rule'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* ========================================================= */}
      {/* ROLLBACK TRANSACTION MODAL */}
      {/* ========================================================= */}
      {isRollbackModalOpen && (
        <div className="fixed inset-0 bg-black/80 backdrop-blur-sm flex items-center justify-center z-50 p-4">
          <div className="bg-slate-950 border border-slate-700 rounded-xl w-full max-w-md shadow-2xl flex flex-col">
            <div className="border-b border-slate-800 p-6 flex justify-between items-center">
              <h2 className="text-xl font-bold text-amber-400">Rollback Transaction</h2>
              <button onClick={() => setIsRollbackModalOpen(false)} className="text-slate-400 hover:text-white text-2xl leading-none">&times;</button>
            </div>
            <form onSubmit={handleRollbackSubmit} className="p-6 space-y-4 bg-slate-900/50">
              <div>
                <label className="block text-xs text-slate-400 mb-1">Reason for Rollback</label>
                <select required value={rollbackData.reason} onChange={(e) => setRollbackData({ ...rollbackData, reason: e.target.value })} className="w-full bg-slate-900 border border-slate-700 rounded p-2 text-sm focus:border-amber-500 outline-none text-slate-200">
                  <option value="Incorrect Policy Applied">Incorrect Policy Applied</option>
                  <option value="Vendor Dispute">Vendor Dispute</option>
                  <option value="Data Entry Error">Data Entry Error</option>
                  <option value="Missing Documentation">Missing Documentation</option>
                  <option value="Other">Other</option>
                </select>
              </div>
              <div>
                <label className="block text-xs text-slate-400 mb-1">Optional Context</label>
                <textarea value={rollbackData.message} onChange={(e) => setRollbackData({ ...rollbackData, message: e.target.value })} placeholder="Add context for the human reviewer..." className="w-full bg-slate-900 border border-slate-700 rounded p-2 text-sm focus:border-amber-500 outline-none text-slate-200 min-h-[100px]"></textarea>
              </div>
              <div className="pt-4 border-t border-slate-800 flex justify-end gap-3 mt-2">
                <button type="button" onClick={() => setIsRollbackModalOpen(false)} className="px-4 py-2 bg-slate-800 text-slate-300 rounded text-sm hover:bg-slate-700">Cancel</button>
                <button type="submit" disabled={isUpdating} className="px-6 py-2 bg-amber-600 text-slate-950 font-bold rounded text-sm hover:bg-amber-500 disabled:opacity-50">
                  {isUpdating ? 'Processing...' : 'Unapprove'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* ========================================================= */}
      {/* EDIT INVOICE MODAL */}
      {/* ========================================================= */}
      {isEditModalOpen && (
        <div className="fixed inset-0 bg-black/80 backdrop-blur-sm flex items-center justify-center z-50 p-4">
          <div className="bg-slate-950 border border-slate-700 rounded-xl w-full max-w-lg shadow-2xl flex flex-col max-h-[90vh]">
            <div className="border-b border-slate-800 p-6 flex justify-between items-center">
              <h2 className="text-xl font-bold text-slate-200">Edit Invoice Override</h2>
              <button onClick={() => setIsEditModalOpen(false)} className="text-slate-400 hover:text-white text-2xl leading-none">&times;</button>
            </div>

            <form onSubmit={handleEditSubmit} className="p-6 overflow-y-auto flex-1 bg-slate-900/50 space-y-5">
              <div className="grid grid-cols-2 gap-4">
                <div><label className="block text-xs text-slate-400 mb-1">Vendor Name</label><input required type="text" value={editFormData.vendor_name} onChange={(e) => setEditFormData({ ...editFormData, vendor_name: e.target.value })} className="w-full bg-slate-900 border border-slate-700 rounded p-2 text-sm focus:border-emerald-500 outline-none text-slate-200" /></div>
                <div><label className="block text-xs text-slate-400 mb-1">Due Date</label><input required type="date" value={editFormData.due_date} onChange={(e) => setEditFormData({ ...editFormData, due_date: e.target.value })} className="w-full bg-slate-900 border border-slate-700 rounded p-2 text-sm focus:border-emerald-500 outline-none text-slate-200" /></div>
              </div>

              <div className="border border-slate-800 rounded-lg bg-slate-950 p-4">
                <div className="flex justify-between items-center mb-3">
                  <h4 className="text-sm font-semibold text-slate-300">Line Items & Calculations</h4>
                  <button type="button" onClick={handleEditAddItem} className="text-xs bg-slate-800 hover:bg-slate-700 text-slate-200 px-2 py-1 rounded">+ Add Item</button>
                </div>
                <div className="space-y-3 max-h-40 overflow-y-auto pr-1">
                  {editFormData.line_items.map((item, idx) => (
                    <div key={idx} className="flex gap-2 items-center">
                      <input required type="text" placeholder="Description" value={item.description} onChange={(e) => handleEditItemChange(idx, 'description', e.target.value)} className="flex-1 bg-slate-900 border border-slate-700 rounded p-1.5 text-xs outline-none focus:border-emerald-500" />
                      <div className="relative w-24"><span className="absolute left-2 top-1.5 text-slate-500 text-xs">$</span><input required type="number" min="0" step="0.01" value={item.unit_price} onChange={(e) => handleEditItemChange(idx, 'unit_price', e.target.value)} className="w-full pl-5 bg-slate-900 border border-slate-700 rounded p-1.5 text-xs outline-none focus:border-emerald-500" /></div>
                      <div className="relative w-20"><span className="absolute left-2 top-1.5 text-slate-500 text-xs">Qty:</span><input required type="number" min="1" value={item.quantity} onChange={(e) => handleEditItemChange(idx, 'quantity', e.target.value)} className="w-full pl-8 bg-slate-900 border border-slate-700 rounded p-1.5 text-xs outline-none focus:border-emerald-500" /></div>
                      <button type="button" onClick={() => handleEditRemoveItem(idx)} className="text-slate-500 hover:text-red-400 p-1">✕</button>
                    </div>
                  ))}
                </div>
              </div>

              <div className="grid grid-cols-4 gap-4">
                <div>
                  <label className="block text-xs text-slate-400 mb-1">Listed Total ($)</label>
                  <input required type="number" step="0.01" value={editFormData.listed_total} onChange={(e) => setEditFormData({ ...editFormData, listed_total: e.target.value })} className="w-full bg-slate-900 border border-slate-700 rounded p-2 text-sm focus:border-emerald-500 outline-none text-slate-200" />
                </div>
                <div>
                  <label className="block text-xs text-slate-400 mb-1">Tax Rate (%)</label>
                  <div className="relative">
                    <input type="number" min="0" step="0.1" value={editTaxRate} onChange={handleEditTaxRateChange} className="w-full bg-slate-900 border border-slate-700 rounded p-2 pr-6 text-sm focus:border-emerald-500 outline-none text-slate-200" placeholder="Opt." />
                    <span className="absolute right-2 top-2 text-slate-500 text-sm">%</span>
                  </div>
                </div>
                <div>
                  <label className="block text-xs text-slate-400 mb-1">Tax Amt ($)</label>
                  <input required type="number" step="0.01" value={editFormData.tax} onChange={handleEditTaxChange} className="w-full bg-slate-900 border border-slate-700 rounded p-2 text-sm focus:border-emerald-500 outline-none text-slate-200" />
                </div>
                <div>
                  <label className="block text-xs text-slate-500 mb-1">Calc (Locked)</label>
                  <input readOnly type="number" value={editCalculatedTotal.toFixed(2)} title="This locked value recalculates automatically based on the items and tax above." className="w-full bg-slate-950 border border-slate-800 rounded p-2 text-sm text-slate-500 outline-none cursor-not-allowed font-mono" />
                </div>
              </div>

              <div className="pt-4 border-t border-slate-800 flex justify-end gap-3 mt-6">
                <button type="button" onClick={() => setIsEditModalOpen(false)} className="px-4 py-2 bg-slate-800 text-slate-300 rounded text-sm hover:bg-slate-700">Cancel</button>
                <button type="submit" disabled={isUpdating} className="px-6 py-2 bg-emerald-600 text-slate-950 font-bold rounded text-sm hover:bg-emerald-500 disabled:opacity-50">
                  {isUpdating ? 'Saving...' : 'Update Database'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* ========================================================= */}
      {/* DATA INGESTION MODAL */}
      {/* ========================================================= */}
      {isUploadOpen && (
        <div className="fixed inset-0 bg-black/80 backdrop-blur-sm flex items-center justify-center z-50 p-4">
          <div className="bg-slate-950 border border-slate-700 rounded-xl w-full max-w-4xl shadow-2xl flex flex-col max-h-[90vh]">
            <div className="border-b border-slate-800 p-6 pb-0">
              <div className="flex justify-between items-center mb-6">
                <h2 className="text-xl font-bold text-slate-200">Data Ingestion Hub</h2>
                <button onClick={() => { setIsUploadOpen(false); setBulkPreviewData(null); setSelectedFile(null); }} className="text-slate-400 hover:text-white text-2xl leading-none">&times;</button>
              </div>
              <div className="flex gap-6 text-sm font-semibold">
                <button onClick={() => { setUploadTab('form'); setBulkPreviewData(null); }} className={`pb-3 border-b-2 transition-colors ${uploadTab === 'form' ? 'border-emerald-500 text-emerald-400' : 'border-transparent text-slate-500 hover:text-slate-300'}`}>Structured Form</button>
                <button onClick={() => { setUploadTab('json'); setBulkPreviewData(null); }} className={`pb-3 border-b-2 transition-colors ${uploadTab === 'json' ? 'border-emerald-500 text-emerald-400' : 'border-transparent text-slate-500 hover:text-slate-300'}`}>Raw JSON</button>
                <button onClick={() => setUploadTab('file')} className={`pb-3 border-b-2 transition-colors ${uploadTab === 'file' ? 'border-emerald-500 text-emerald-400' : 'border-transparent text-slate-500 hover:text-slate-300'}`}>Bulk Upload</button>
              </div>
            </div>

            <div className="p-6 overflow-y-auto flex-1 bg-slate-900/50">
              {uploadTab === 'form' && (
                <div className="space-y-5">
                  <div className="grid grid-cols-2 gap-4">
                    <div><label className="block text-xs text-slate-400 mb-1">Vendor Name</label><input type="text" value={formVendor} onChange={(e) => setFormVendor(e.target.value)} className="w-full bg-slate-900 border border-slate-700 rounded p-2 text-sm focus:border-emerald-500 outline-none" placeholder="e.g., GitHub" /></div>
                    <div><label className="block text-xs text-slate-400 mb-1">Due Date</label><input type="date" value={formDate} onChange={(e) => setFormDate(e.target.value)} className="w-full bg-slate-900 border border-slate-700 rounded p-2 text-sm focus:border-emerald-500 outline-none text-slate-200" /></div>
                  </div>
                  <div className="border border-slate-800 rounded-lg bg-slate-950 p-4">
                    <div className="flex justify-between items-center mb-3">
                      <h4 className="text-sm font-semibold text-slate-300">Line Items</h4>
                      <button onClick={handleAddLineItem} className="text-xs bg-slate-800 hover:bg-slate-700 text-slate-200 px-2 py-1 rounded">+ Add Item</button>
                    </div>
                    <div className="space-y-3">
                      {formLineItems.map((item, idx) => (
                        <div key={idx} className="flex gap-2 items-center">
                          <input type="text" placeholder="Description" value={item.description} onChange={(e) => handleLineItemChange(idx, 'description', e.target.value)} className="flex-1 bg-slate-900 border border-slate-700 rounded p-1.5 text-xs outline-none focus:border-emerald-500" />
                          <div className="relative w-24"><span className="absolute left-2 top-1.5 text-slate-500 text-xs">$</span><input type="number" min="0" step="0.01" value={item.unit_price} onChange={(e) => handleLineItemChange(idx, 'unit_price', e.target.value)} className="w-full pl-5 bg-slate-900 border border-slate-700 rounded p-1.5 text-xs outline-none focus:border-emerald-500" /></div>
                          <div className="relative w-20"><span className="absolute left-2 top-1.5 text-slate-500 text-xs">Qty:</span><input type="number" min="1" value={item.quantity} onChange={(e) => handleLineItemChange(idx, 'quantity', e.target.value)} className="w-full pl-8 bg-slate-900 border border-slate-700 rounded p-1.5 text-xs outline-none focus:border-emerald-500" /></div>
                          <button onClick={() => handleRemoveLineItem(idx)} className="text-slate-500 hover:text-red-400 p-1">✕</button>
                        </div>
                      ))}
                    </div>
                  </div>

                  <div className="grid grid-cols-4 gap-4 border-t border-slate-800 pt-4">
                    <div>
                      <label className="block text-xs text-slate-400 mb-1">Subtotal (Auto)</label>
                      <div className="w-full bg-slate-900/50 border border-slate-800 rounded p-2 text-sm text-slate-500 font-mono">${calculatedSubtotal.toFixed(2)}</div>
                    </div>
                    <div>
                      <label className="block text-xs text-slate-400 mb-1">Tax Rate (%)</label>
                      <div className="relative">
                        <input type="number" min="0" step="0.1" value={formTaxRate} onChange={handleFormTaxRateChange} className="w-full bg-slate-900 border border-slate-700 rounded p-2 pr-6 text-sm focus:border-emerald-500 outline-none text-slate-200" placeholder="Opt." />
                        <span className="absolute right-2 top-2 text-slate-500 text-sm">%</span>
                      </div>
                    </div>
                    <div>
                      <label className="block text-xs text-slate-400 mb-1">Tax Amount</label>
                      <div className="relative">
                        <span className="absolute left-2 top-2 text-slate-500 text-sm">$</span>
                        <input type="number" min="0" step="0.01" value={formTax} onChange={handleFormTaxChange} className="w-full pl-6 bg-slate-900 border border-slate-700 rounded p-2 text-sm focus:border-emerald-500 outline-none text-slate-200" />
                      </div>
                    </div>
                    <div>
                      <label className="block text-xs text-emerald-500/80 mb-1 font-bold">Total Match</label>
                      <div className="w-full bg-emerald-950/30 border border-emerald-900/50 rounded p-2 text-sm text-emerald-400 font-mono font-bold">${calculatedTotal.toFixed(2)}</div>
                    </div>
                  </div>
                </div>
              )}
              {uploadTab === 'json' && (
                <div className="h-full flex flex-col">
                  <textarea className="flex-1 w-full min-h-[300px] bg-slate-900 text-emerald-300 border border-slate-700 rounded p-4 font-mono text-xs focus:outline-none focus:border-emerald-500" placeholder='{ "vendor": "GitHub", "line_items": [] }' value={invoiceJson} onChange={(e) => setInvoiceJson(e.target.value)} />
                </div>
              )}

              {/* --- FILE UPLOAD UI --- */}
              {uploadTab === 'file' && !bulkPreviewData && (
                <div className="h-full flex flex-col items-center justify-center border-2 border-dashed border-slate-700 rounded-lg p-10 bg-slate-950">
                  <div className="text-4xl mb-4 text-slate-500">📁</div>
                  <h3 className="text-lg font-semibold text-slate-300 mb-2">Drag & Drop Files Here</h3>
                  <label className="bg-slate-800 hover:bg-slate-700 text-slate-200 px-6 py-2 rounded cursor-pointer transition-colors text-sm font-semibold">
                    Browse Files <input type="file" className="hidden" accept=".csv, .xlsx, .txt" onChange={(e) => setSelectedFile(e.target.files[0])} />
                  </label>
                  {selectedFile && <div className="mt-6 p-3 bg-slate-900 border border-slate-700 rounded flex items-center justify-between w-full max-w-sm"><span className="text-xs text-emerald-400 truncate font-mono">{selectedFile.name}</span><button onClick={() => setSelectedFile(null)} className="text-slate-500 hover:text-white">✕</button></div>}
                </div>
              )}

              {/* --- PREVIEW TABLE UI (EDITABLE) --- */}
              {uploadTab === 'file' && bulkPreviewData && (
                <div className="h-full flex flex-col">
                  {wasStructured ? (
                    <div className="bg-emerald-900/30 border border-emerald-800 text-emerald-300 p-3 rounded-lg mb-4 text-xs font-semibold">
                      Format Validated: Structure verified. Review your data before submission.
                    </div>
                  ) : (
                    <div className="bg-amber-900/30 border border-amber-800 text-amber-300 p-3 rounded-lg mb-4 text-xs font-semibold">
                      Unstructured Data Detected: AI attempted extraction. Please review and fill missing values highlighted in orange.
                    </div>
                  )}

                  <div className="flex justify-between items-center mb-3">
                    <h3 className="text-sm font-semibold text-slate-200">Review Data ({bulkPreviewData.length} records)</h3>
                    <button onClick={() => setBulkPreviewData(null)} className="text-xs text-slate-400 hover:text-slate-200">Clear & Reselect</button>
                  </div>

                  <div className="flex-1 overflow-x-auto overflow-y-auto bg-slate-950 border border-slate-800 rounded-lg">
                    <table className="w-full text-left text-xs text-slate-300 whitespace-nowrap min-w-max">
                      <thead className="bg-slate-900 text-slate-400 sticky top-0">
                        <tr>
                          <th className="p-2 border-b border-slate-800">Vendor</th>
                          <th className="p-2 border-b border-slate-800">Due Date</th>
                          <th className="p-2 border-b border-slate-800">Description</th>
                          <th className="p-2 border-b border-slate-800 w-20">Price</th>
                          <th className="p-2 border-b border-slate-800 w-16">Qty</th>
                          <th className="p-2 border-b border-slate-800 w-20">Tax</th>
                          <th className="p-2 border-b border-slate-800 w-24">Total</th>
                          <th className="p-2 border-b border-slate-800 w-10 text-center">Action</th>
                        </tr>
                      </thead>
                      <tbody>
                        {bulkPreviewData.map((row, idx) => (
                          <tr key={idx} className="border-b border-slate-800/50 hover:bg-slate-900/50">
                            <td className="p-1">
                              <input type="text" value={row.vendor || ''} onChange={(e) => handlePreviewChange(idx, 'vendor', e.target.value)}
                                className={`w-full bg-slate-900 border rounded p-1.5 outline-none ${!row.vendor ? 'border-amber-500/80 bg-amber-950/20 placeholder-amber-700' : 'border-slate-700 focus:border-emerald-500'}`} placeholder="Required" />
                            </td>
                            <td className="p-1">
                              <input type="text" value={row.due_date?.split(' ')[0] || ''} onChange={(e) => handlePreviewChange(idx, 'due_date', e.target.value)}
                                className={`w-full bg-slate-900 border rounded p-1.5 outline-none ${!row.due_date ? 'border-amber-500/80 bg-amber-950/20 placeholder-amber-700' : 'border-slate-700 focus:border-emerald-500'}`} placeholder="YYYY-MM-DD" />
                            </td>
                            <td className="p-1">
                              <input type="text" value={row.line_items[0]?.description || ''} onChange={(e) => handlePreviewChange(idx, 'description', e.target.value)}
                                className={`w-full bg-slate-900 border rounded p-1.5 outline-none ${!row.line_items[0]?.description ? 'border-amber-500/80 bg-amber-950/20 placeholder-amber-700' : 'border-slate-700 focus:border-emerald-500'}`} placeholder="Description" />
                            </td>
                            <td className="p-1">
                              <input type="number" value={row.line_items[0]?.unit_price ?? ''} onChange={(e) => handlePreviewChange(idx, 'unit_price', e.target.value)}
                                className={`w-full bg-slate-900 border rounded p-1.5 outline-none font-mono ${row.line_items[0]?.unit_price == null || row.line_items[0]?.unit_price === '' ? 'border-amber-500/80 bg-amber-950/20' : 'border-slate-700 focus:border-emerald-500'}`} placeholder="0" />
                            </td>
                            <td className="p-1">
                              <input type="number" value={row.line_items[0]?.quantity ?? ''} onChange={(e) => handlePreviewChange(idx, 'quantity', e.target.value)}
                                className={`w-full bg-slate-900 border rounded p-1.5 outline-none font-mono ${row.line_items[0]?.quantity == null || row.line_items[0]?.quantity === '' ? 'border-amber-500/80 bg-amber-950/20' : 'border-slate-700 focus:border-emerald-500'}`} placeholder="1" />
                            </td>
                            <td className="p-1">
                              <input type="number" value={row.tax ?? ''} onChange={(e) => handlePreviewChange(idx, 'tax', e.target.value)}
                                className={`w-full bg-slate-900 border rounded p-1.5 outline-none font-mono ${row.tax == null || row.tax === '' ? 'border-amber-500/80 bg-amber-950/20' : 'border-slate-700 focus:border-emerald-500'}`} placeholder="0" />
                            </td>
                            <td className="p-1">
                              <input type="number" value={row.total ?? ''} onChange={(e) => handlePreviewChange(idx, 'total', e.target.value)}
                                className={`w-full bg-slate-900 border rounded p-1.5 outline-none font-mono text-emerald-400 font-bold ${row.total == null || row.total === '' ? 'border-amber-500/80 bg-amber-950/20' : 'border-slate-700 focus:border-emerald-500'}`} placeholder="0" />
                            </td>
                            <td className="p-1 text-center">
                              <button onClick={() => handlePreviewDelete(idx)} className="text-slate-500 hover:text-red-400 bg-slate-900 hover:bg-slate-800 p-1.5 rounded border border-slate-700 transition-colors">🗑️</button>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              )}
            </div>

            <div className="border-t border-slate-800 p-6 flex justify-end">
              <button onClick={handleUploadSubmit} disabled={isUploading || (uploadTab === 'file' && !selectedFile && !bulkPreviewData)} className="bg-emerald-600 hover:bg-emerald-500 text-slate-950 font-bold py-2 px-8 rounded transition-colors disabled:opacity-50 flex items-center gap-2 text-sm">
                {isUploading ? <><span className="w-4 h-4 border-2 border-slate-950 border-t-transparent rounded-full animate-spin"></span> Processing...</> :
                  (uploadTab === 'file' && !bulkPreviewData) ? 'Preview Data' : 'Submit to Pipeline'}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* ========================================================= */}
      {/* FLOATING CHAT WIDGET */}
      {/* ========================================================= */}
      <div className="fixed bottom-6 right-6 z-40 flex flex-col items-end">
        {isChatOpen && (
          <div className="bg-slate-950 border border-slate-700 rounded-xl shadow-2xl w-80 sm:w-96 h-[28rem] mb-4 flex flex-col overflow-hidden animate-in slide-in-from-bottom-5 fade-in duration-200">
            <div className="bg-slate-900 p-3 border-b border-slate-800 flex justify-between items-center">
              <div className="flex items-center gap-2"><span className="text-xl">🤖</span><span className="font-bold text-emerald-400 text-sm">Policy Agent</span></div>
              <button onClick={() => setIsChatOpen(false)} className="text-slate-400 hover:text-white text-xl leading-none">&times;</button>
            </div>
            <div className="flex-1 overflow-y-auto p-4 space-y-4 bg-slate-950">
              {chatHistory.map((msg, idx) => (
                <div key={idx} className={`flex ${msg.role === 'user' ? 'justify-end' : 'justify-start'}`}>
                  <div className={`p-3 rounded-lg text-xs leading-relaxed max-w-[85%] ${msg.role === 'user' ? 'bg-emerald-900/40 text-emerald-100 border border-emerald-800/50 rounded-br-none' : 'bg-slate-800/80 text-slate-300 border border-slate-700 rounded-bl-none'}`}>{msg.text}</div>
                </div>
              ))}
              {isChatting && (
                <div className="flex justify-start"><div className="p-3 rounded-lg text-xs bg-slate-800/50 text-slate-400 border border-slate-700/50 rounded-bl-none flex items-center gap-2"><span className="w-2 h-2 bg-emerald-500 rounded-full animate-pulse"></span> Agent is analyzing policy...</div></div>
              )}
            </div>
            <div className="p-3 bg-slate-900 border-t border-slate-800">
              <form onSubmit={(e) => { e.preventDefault(); handleAskCompliance(); }} className="flex gap-2">
                <input type="text" value={chatQuery} onChange={(e) => setChatQuery(e.target.value)} placeholder="Ask a policy question..." className="flex-1 bg-slate-950 text-slate-200 text-xs border border-slate-700 rounded-md px-3 py-2 focus:outline-none focus:border-emerald-500" />
                <button type="submit" disabled={isChatting || !chatQuery.trim()} className="bg-emerald-600 hover:bg-emerald-500 disabled:bg-emerald-800/50 text-slate-950 px-4 rounded-md text-xs font-bold">Send</button>
              </form>
            </div>
          </div>
        )}
        <button onClick={() => setIsChatOpen(!isChatOpen)} className="bg-emerald-600 hover:bg-emerald-500 shadow-lg shadow-emerald-900/30 text-slate-950 rounded-full p-4 transition-transform hover:scale-105 flex items-center justify-center">
          <svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="m3 21 1.9-5.7a8.5 8.5 0 1 1 3.8 3.8z" /></svg>
        </button>
      </div>
    </div>
  );
}