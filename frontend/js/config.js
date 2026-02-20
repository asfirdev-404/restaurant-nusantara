// Odoo API Configuration
const ODOO_URL = 'http://127.0.0.1:8069';

// API Helper Functions
async function callOdooAPI(endpoint, params = {}) {
    console.log('🔵 Calling API:', ODOO_URL + endpoint);
    console.log('📤 Params:', params);
    
    try {
        const response = await fetch(`${ODOO_URL}${endpoint}`, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
            },
            body: JSON.stringify({
                jsonrpc: '2.0',
                method: 'call',
                params: params
            })
        });
        
        const data = await response.json();
        console.log('📥 Response:', data);
        return data.result;
    } catch (error) {
        console.error('❌ API Error:', error);
        throw error;
    }
}

// Format currency
function formatCurrency(amount) {
    return new Intl.NumberFormat('id-ID', {
        style: 'currency',
        currency: 'IDR',
        minimumFractionDigits: 0
    }).format(amount);
}

// Format date
function formatDate(dateString) {
    const date = new Date(dateString);
    return new Intl.DateTimeFormat('id-ID', {
        weekday: 'long',
        year: 'numeric',
        month: 'long',
        day: 'numeric',
        hour: '2-digit',
        minute: '2-digit'
    }).format(date);
}