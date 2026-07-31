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

  // Fetch all invoices
  const fetchInvoices = async () => {
    try {
      setLoadingInvoices(true);
      const res = await fetch(`${API_BASE_URL}/invoices`);
      if (!res.ok) throw new Error(`Failed to fetch invoices: HTTP ${res.status}`);
      const data = await res.json();
      setInvoices(data.invoices || []);
    } catch (err) {
      console.error(err);
      setError(err.message);
    } finally {
      setLoadingInvoices(false);
    }
  };

  // Fetch pending actions
  const fetchPendingActions = async () => {
    try {
      setLoadingActions(true);
      const res = await fetch(`${API_BASE_URL}/actions?status=pending`);
      if (!res.ok) throw new Error(`Failed to fetch pending actions: HTTP ${res.status}`);
      const data = await res.json();
      setPendingActions(data.actions || []);
    } catch (err) {
      console.error(err);
      setError(err.message);
    } finally {
      setLoadingActions(false);
    }
  };

  // Fetch other actions (sent, rejected) to have full policy analysis history
  const fetchAllActions = async () => {
    try {
      const [sentRes, rejectedRes] = await Promise.all([
        fetch(`${API_BASE_URL}/actions?status=sent`),
        fetch(`${API_BASE_URL}/actions?status=rejected`)
      ]);
      const sentData = sentRes.ok ? await sentRes.json() : { actions: [] };
      const rejectedData = rejectedRes.ok ? await rejectedRes.json() : { actions: [] };

      setAllActions([...(sentData.actions || []), ...(rejectedData.actions || [])]);
    } catch (err) {
      console.error("Error fetching non-pending actions history:", err);
    }
  };

  useEffect(() => {
    fetchInvoices();
    fetchPendingActions();
    fetchAllActions();
  }, []);

  // Handle Approve Action
  const handleApprove = async (actionId) => {
    try {
      setProcessingActionId(actionId);
      setError(null);
      setSuccessMessage(null);
      const res = await fetch(`${API_BASE_URL}/actions/${actionId}/approve`, {
        method: 'POST',
      });
      if (!res.ok) throw new Error(`Approve failed: HTTP ${res.status}`);
      const data = await res.json();
      setSuccessMessage(data.message || `Action ${actionId} approved successfully.`);

      // Re-fetch data
      await Promise.all([fetchInvoices(), fetchPendingActions(), fetchAllActions()]);

      // Clear selected invoice if it was affected
      setSelectedInvoice(null);
    } catch (err) {
      console.error(err);
      setError(err.message);
    } finally {
      setProcessingActionId(null);
    }
  };

  // Handle Reject Action
  const handleReject = async (actionId) => {
    try {
      setProcessingActionId(actionId);
      setError(null);
      setSuccessMessage(null);
      const res = await fetch(`${API_BASE_URL}/actions/${actionId}/reject`, {
        method: 'POST',
      });
      if (!res.ok) throw new Error(`Reject failed: HTTP ${res.status}`);
      const data = await res.json();
      setSuccessMessage(data.message || `Action ${actionId} rejected successfully.`);

      // Re-fetch data
      await Promise.all([fetchInvoices(), fetchPendingActions(), fetchAllActions()]);

      // Clear selected invoice if it was affected
      setSelectedInvoice(null);
    } catch (err) {
      console.error(err);
      setError(err.message);
    } finally {
      setProcessingActionId(null);
    }
  };

  // Find policy analysis for an invoice
  const getPolicyAnalysis = (invoiceId) => {
    // Check pending actions first
    const pendingMatch = pendingActions.find(a => a.invoice_id === invoiceId);
    if (pendingMatch) {
      return {
        decision: pendingMatch.payload?.agent_decision || "No decision detail found.",
        status: "Pending Human Review"
      };
    }
    // Check historical actions
    const historyMatch = allActions.find(a => a.invoice_id === invoiceId);
    if (historyMatch) {
      return {
        decision: historyMatch.payload?.agent_decision || "No decision detail found.",
        status: historyMatch.status.toUpperCase()
      };
    }
    return null;
  };

  return (
    <div className="min-h-screen bg-slate-900 text-slate-100 font-sans">
      {/* Header Banner */}
      <header className="border-b border-slate-800 bg-slate-950 px-6 py-4 shadow-lg">
        <div className="max-w-7xl mx-auto flex justify-between items-center">
          <div className="flex items-center gap-3">
            <div className="h-8 w-8 rounded bg-emerald-500 flex items-center justify-center font-bold text-slate-950">M</div>
            <h1 className="text-xl font-bold tracking-tight">METRO Pakistan <span className="text-emerald-400 font-normal">Compliance Hub</span></h1>
          </div>
          <div className="flex items-center gap-4 text-sm text-slate-400">
            <span>Server: <span className="text-emerald-400 font-mono">127.0.0.1:8000</span></span>
            <button
              onClick={() => { fetchInvoices(); fetchPendingActions(); fetchAllActions(); }}
              className="px-3 py-1 bg-slate-800 hover:bg-slate-700 text-slate-200 rounded transition-colors text-xs"
            >
              Refresh Data
            </button>
          </div>
        </div>
      </header>

      {/* Main Content Area */}
      <main className="max-w-7xl mx-auto px-6 py-8">

        {/* Error / Success Notifications */}
        {error && (
          <div className="mb-6 p-4 bg-red-950/60 border border-red-800/80 rounded-lg text-red-200 flex justify-between items-center">
            <span><strong>Error:</strong> {error}</span>
            <button onClick={() => setError(null)} className="text-red-400 hover:text-red-200">✕</button>
          </div>
        )}

        {successMessage && (
          <div className="mb-6 p-4 bg-emerald-950/60 border border-emerald-800/80 rounded-lg text-emerald-200 flex justify-between items-center">
            <span><strong>Success:</strong> {successMessage}</span>
            <button onClick={() => setSuccessMessage(null)} className="text-emerald-400 hover:text-emerald-200">✕</button>
          </div>
        )}

        <div className="grid grid-cols-1 lg:grid-cols-12 gap-8">

          {/* Column 1: Processed Invoices (4 Cols) */}
          <section className="lg:col-span-4 bg-slate-950 border border-slate-800 rounded-xl p-6 shadow-sm">
            <h2 className="text-lg font-semibold mb-4 text-slate-200 border-b border-slate-800 pb-2">Processed Invoices</h2>

            {loadingInvoices ? (
              <div className="flex flex-col items-center justify-center py-12 text-slate-400 gap-3">
                <div className="w-6 h-6 border-2 border-emerald-400 border-t-transparent rounded-full animate-spin"></div>
                <p className="text-sm">Loading invoices...</p>
              </div>
            ) : invoices.length === 0 ? (
              <div className="text-center py-12 text-slate-500">
                <p>No processed invoices found.</p>
              </div>
            ) : (
              <div className="space-y-3 overflow-y-auto max-h-[600px] pr-2">
                {invoices.map((inv) => {
                  const isSelected = selectedInvoice?.id === inv.id;
                  return (
                    <div
                      key={inv.id}
                      onClick={() => setSelectedInvoice(inv)}
                      className={`p-4 rounded-lg cursor-pointer border transition-all ${isSelected
                          ? 'bg-slate-800/80 border-emerald-500/80 shadow-md shadow-emerald-950/10'
                          : 'bg-slate-900 border-slate-800/60 hover:bg-slate-800/40 hover:border-slate-700'
                        }`}
                    >
                      <div className="flex justify-between items-start mb-2">
                        <h3 className="font-semibold text-slate-100 truncate max-w-[150px]">{inv.vendor_name}</h3>
                        <span className="text-xs text-slate-400 font-mono">#{inv.id}</span>
                      </div>

                      <div className="flex justify-between items-center text-xs text-slate-400 mb-3">
                        <span>Due: {inv.due_date || 'N/A'}</span>
                        <span className="font-medium text-slate-200">${inv.listed_total?.toFixed(2)}</span>
                      </div>

                      <div className="flex justify-between items-center">
                        <span className={`px-2 py-0.5 rounded text-[10px] font-semibold ${inv.math_valid
                            ? 'bg-emerald-950 text-emerald-400 border border-emerald-900/60'
                            : 'bg-red-950 text-red-400 border border-red-900/60'
                          }`}>
                          {inv.math_valid ? 'Math Valid' : 'Math Error'}
                        </span>
                        <span className="text-[10px] text-slate-500">Click to view details</span>
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </section>

          {/* Column 2: Invoice Details & Policy Audit (5 Cols) */}
          <section className="lg:col-span-5 bg-slate-950 border border-slate-800 rounded-xl p-6 shadow-sm flex flex-col">
            <h2 className="text-lg font-semibold mb-4 text-slate-200 border-b border-slate-800 pb-2">Compliance Detail</h2>

            {!selectedInvoice ? (
              <div className="flex-1 flex flex-col items-center justify-center text-slate-500 py-16 text-center">
                <div className="h-12 w-12 rounded-full border border-dashed border-slate-800 flex items-center justify-center text-xl mb-3">🔍</div>
                <p>Select an invoice from the list to inspect compliance notes and math totals.</p>
              </div>
            ) : (
              <div className="space-y-6 flex-1 flex flex-col">
                {/* Extracted Fields Card */}
                <div className="bg-slate-900 border border-slate-800/80 rounded-lg p-5">
                  <div className="flex justify-between items-center mb-4">
                    <h3 className="font-bold text-slate-100 text-base">{selectedInvoice.vendor_name}</h3>
                    <span className="text-xs text-slate-400 font-mono bg-slate-950 px-2 py-1 rounded">Invoice ID: {selectedInvoice.id}</span>
                  </div>

                  <div className="grid grid-cols-2 gap-y-4 gap-x-2 text-xs">
                    <div>
                      <span className="text-slate-500 block mb-0.5">Due Date</span>
                      <span className="text-slate-200 font-semibold">{selectedInvoice.due_date || 'N/A'}</span>
                    </div>
                    <div>
                      <span className="text-slate-500 block mb-0.5">Math Audit</span>
                      <span className={`font-semibold ${selectedInvoice.math_valid ? 'text-emerald-400' : 'text-red-400'}`}>
                        {selectedInvoice.math_valid ? 'Passed' : 'Failed'}
                      </span>
                    </div>
                    <div>
                      <span className="text-slate-500 block mb-0.5">Listed Total</span>
                      <span className="text-slate-200 font-mono font-semibold">${selectedInvoice.listed_total?.toFixed(2)}</span>
                    </div>
                    <div>
                      <span className="text-slate-500 block mb-0.5">Calculated Total</span>
                      <span className="text-slate-200 font-mono font-semibold">${selectedInvoice.calculated_total?.toFixed(2)}</span>
                    </div>
                  </div>
                </div>

                {/* Policy Analysis / Agent Audit Notes */}
                <div className="flex-1 flex flex-col">
                  <h4 className="text-sm font-semibold text-slate-300 mb-2">Agent Policy Analysis</h4>
                  {(() => {
                    const audit = getPolicyAnalysis(selectedInvoice.id);
                    if (!audit) {
                      return (
                        <div className="p-4 bg-slate-900/60 border border-slate-800/60 rounded-lg text-slate-500 text-xs italic flex-1 flex items-center justify-center">
                          No policy compliance notes logged for this invoice.
                        </div>
                      );
                    }
                    return (
                      <div className="flex-1 flex flex-col gap-3">
                        <div className="flex justify-between items-center text-xs">
                          <span className="text-slate-400">Flow State:</span>
                          <span className={`px-2 py-0.5 rounded-full font-bold text-[10px] ${audit.status === 'PENDING HUMAN REVIEW'
                              ? 'bg-amber-950/80 text-amber-400 border border-amber-900/55'
                              : audit.status === 'SENT' || audit.status === 'APPROVED'
                                ? 'bg-emerald-950/85 text-emerald-400 border border-emerald-900/55'
                                : 'bg-slate-800 text-slate-300'
                            }`}>
                            {audit.status}
                          </span>
                        </div>
                        <div className="bg-slate-950 border border-slate-800/60 rounded-lg p-4 font-mono text-xs text-slate-300 whitespace-pre-wrap flex-1 overflow-y-auto max-h-[300px]">
                          {audit.decision}
                        </div>
                      </div>
                    );
                  })()}
                </div>
              </div>
            )}
          </section>

          {/* Column 3: Pending Actions / Human in Loop (3 Cols) */}
          <section className="lg:col-span-3 bg-slate-950 border border-slate-800 rounded-xl p-6 shadow-sm">
            <h2 className="text-lg font-semibold mb-4 text-slate-200 border-b border-slate-800 pb-2">Pending Actions</h2>

            {loadingActions ? (
              <div className="flex flex-col items-center justify-center py-12 text-slate-400 gap-3">
                <div className="w-6 h-6 border-2 border-emerald-400 border-t-transparent rounded-full animate-spin"></div>
                <p className="text-sm">Loading actions...</p>
              </div>
            ) : pendingActions.length === 0 ? (
              <div className="text-center py-12 bg-slate-900/30 border border-dashed border-slate-800 rounded-lg text-slate-500">
                <div className="text-2xl mb-1">🎉</div>
                <p className="text-xs">All clear! No actions pending human approval.</p>
              </div>
            ) : (
              <div className="space-y-4 max-h-[600px] overflow-y-auto pr-1">
                {pendingActions.map((action) => {
                  const isProcessing = processingActionId === action.id;
                  const agentDecisionText = action.payload?.agent_decision || '';

                  return (
                    <div key={action.id} className="bg-slate-900 border border-slate-800 rounded-lg p-4 space-y-3">
                      <div className="flex justify-between items-center text-xs">
                        <span className="text-slate-400 font-mono">Invoice #{action.invoice_id}</span>
                        <span className="px-1.5 py-0.5 bg-indigo-950 text-indigo-400 rounded text-[9px] border border-indigo-900/60">
                          {action.action_type}
                        </span>
                      </div>

                      <div className="text-xs text-slate-300 bg-slate-950 p-2.5 rounded border border-slate-800/40 max-h-[120px] overflow-y-auto font-mono whitespace-pre-wrap">
                        {agentDecisionText || 'No payload decision logged.'}
                      </div>

                      <div className="flex gap-2 pt-1">
                        <button
                          disabled={isProcessing}
                          onClick={() => handleApprove(action.id)}
                          className="flex-1 py-1.5 bg-emerald-600 hover:bg-emerald-500 disabled:bg-emerald-800/50 text-slate-950 font-bold rounded text-xs transition-colors flex items-center justify-center gap-1"
                        >
                          {isProcessing && processingActionId === action.id ? (
                            <span className="w-3.5 h-3.5 border-2 border-slate-950 border-t-transparent rounded-full animate-spin"></span>
                          ) : 'Approve'}
                        </button>
                        <button
                          disabled={isProcessing}
                          onClick={() => handleReject(action.id)}
                          className="flex-1 py-1.5 bg-red-600 hover:bg-red-500 disabled:bg-red-800/50 text-slate-200 font-bold rounded text-xs border border-red-700/60 transition-colors flex items-center justify-center gap-1"
                        >
                          {isProcessing && processingActionId === action.id ? (
                            <span className="w-3.5 h-3.5 border-2 border-slate-200 border-t-transparent rounded-full animate-spin"></span>
                          ) : 'Reject'}
                        </button>
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </section>

        </div>
      </main>

      {/* Footer */}
      <footer className="mt-20 border-t border-slate-800 bg-slate-950 py-6 text-center text-xs text-slate-500">
        <p>© 2026 METRO Pakistan Finance & Auditing Loop. All rights reserved.</p>
      </footer>
    </div>
  );
}