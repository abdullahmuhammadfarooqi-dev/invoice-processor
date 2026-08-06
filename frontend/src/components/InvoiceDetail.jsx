import React from 'react';

export default function InvoiceDetail({ selectedInvoice, policyAnalysis }) {
    if (!selectedInvoice) {
        return (
            <div className="flex-1 flex flex-col items-center justify-center text-slate-500 py-16 text-center">
                <div className="h-12 w-12 rounded-full border border-dashed border-slate-800 flex items-center justify-center text-xl mb-3">🔍</div>
                <p>Select an invoice from the list to inspect compliance notes and math totals.</p>
            </div>
        );
    }

    const audit = policyAnalysis;

    return (
        <div className="space-y-6 flex-1 flex flex-col">
            <div className="bg-slate-900 border border-slate-800/80 rounded-lg p-5">
                <div className="flex justify-between items-center mb-4">
                    <h3 className="font-bold text-slate-100 text-base">{selectedInvoice.vendor_name}</h3>
                    <span className="text-xs text-slate-400 font-mono bg-slate-950 px-2 py-1 rounded">Invoice ID: {selectedInvoice.id}</span>
                </div>

                <div className="grid grid-cols-2 gap-y-4 gap-x-2 text-xs mb-4">
                    <div><span className="text-slate-500 block mb-0.5">Due Date</span><span className="text-slate-200 font-semibold">{selectedInvoice.due_date || 'N/A'}</span></div>
                    <div><span className="text-slate-500 block mb-0.5">Math Audit</span><span className={`font-semibold ${selectedInvoice.math_valid ? 'text-emerald-400' : 'text-red-400'}`}>{selectedInvoice.math_valid ? 'Passed' : 'Failed'}</span></div>
                </div>

                {/* --- REQUIRED LINE ITEM MULTI-LINE UI FIX --- */}
                <div className="mt-4 pt-4 border-t border-slate-800">
                    <h4 className="font-semibold text-slate-300 text-xs mb-2">Line Items</h4>
                    <div className="space-y-2 max-h-32 overflow-y-auto pr-1">
                        {selectedInvoice.line_items && selectedInvoice.line_items.map((item, index) => (
                            <div key={index} className="bg-slate-950 border border-slate-800/50 p-2 rounded flex justify-between items-center">
                                <span className="text-xs text-slate-300">{item.description}</span>
                                <span className="text-xs font-mono text-emerald-400">
                                    {item.quantity || 1} x ${item.unit_price}
                                </span>
                            </div>
                        ))}
                        {(!selectedInvoice.line_items || selectedInvoice.line_items.length === 0) && (
                            <div className="text-xs text-slate-500">No line items extracted.</div>
                        )}
                    </div>

                    <div className="mt-3 pt-3 border-t border-slate-800/50 flex justify-between text-xs">
                        <span className="text-slate-400">Subtotal:</span>
                        <span className="text-slate-200">${selectedInvoice.subtotal?.toFixed(2) ?? '0.00'}</span>
                    </div>
                    <div className="mt-1 flex justify-between text-xs">
                        <span className="text-slate-400">Tax:</span>
                        <span className="text-slate-200">${selectedInvoice.tax?.toFixed(2) ?? '0.00'}</span>
                    </div>
                    <div className="mt-1 flex justify-between text-xs font-bold">
                        <span className="text-slate-300">Grand Total:</span>
                        <span className={selectedInvoice.math_valid ? 'text-emerald-400' : 'text-red-400'}>${selectedInvoice.listed_total?.toFixed(2)}</span>
                    </div>
                </div>
            </div>

            <div className="flex-1 flex flex-col">
                <h4 className="text-sm font-semibold text-slate-300 mb-2">Agent Policy Analysis</h4>
                {!audit ? (
                    <div className="p-4 bg-slate-900/60 border border-slate-800/60 rounded-lg text-slate-500 text-xs italic flex-1 flex items-center justify-center">No policy compliance notes logged for this invoice.</div>
                ) : (
                    <div className="flex-1 flex flex-col gap-3">
                        <div className="flex justify-between items-center text-xs">
                            <span className="text-slate-400">Flow State:</span>
                            <span className={`px-2 py-0.5 rounded-full font-bold text-[10px] ${audit.status.includes('PENDING') ? 'bg-amber-950/80 text-amber-400 border border-amber-900/55' : 'bg-emerald-950/85 text-emerald-400 border border-emerald-900/55'}`}>{audit.status}</span>
                        </div>
                        <div className="bg-slate-950 border border-slate-800/60 rounded-lg p-4 font-mono text-xs text-slate-300 whitespace-pre-wrap flex-1 overflow-y-auto max-h-[300px]">{audit.decision}</div>
                    </div>
                )}
            </div>
        </div>
    );
}