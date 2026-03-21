/* ========================================
   LUNE - Billing System
   Complete JavaScript Logic
   ======================================== */

/* ========================================
   App State
   ======================================== */

const APP_STATE = {
    currentUser: null,
    currentBill: null,
    authToken: localStorage.getItem('lune_auth_token') || null,
    bills: [],
};

// API Base URL
const API_BASE_URL = 'http://127.0.0.1:5000/api';

/* ========================================
   DOM Helper Functions
   ======================================== */

function safeGetElement(selector, type = 'id') {
    try {
        let element;
        if (type === 'id') {
            element = document.getElementById(selector);
        } else if (type === 'query') {
            element = document.querySelector(selector);
        } else if (type === 'class') {
            element = document.getElementsByClassName(selector)[0];
        }
        
        if (!element) {
            console.warn(`⚠️ DOM ELEMENT NOT FOUND: ${type}="${selector}"`);
            return null;
        }
        return element;
    } catch (error) {
        console.error(`❌ ERROR ACCESSING DOM: ${type}="${selector}"`, error);
        return null;
    }
}

function safeAddClass(selector, className, type = 'id') {
    const element = safeGetElement(selector, type);
    if (element) {
        element.classList.add(className);
    }
}

function safeRemoveClass(selector, className, type = 'id') {
    const element = safeGetElement(selector, type);
    if (element) {
        element.classList.remove(className);
    }
}

/* ========================================
   Initialization
   ======================================== */

document.addEventListener('DOMContentLoaded', async () => {
    // Check if user is logged in via token
    if (APP_STATE.authToken) {
        // Try to load user from token (you can add user info to JWT or fetch from /api/profile)
        const token = APP_STATE.authToken;
        const decoded = JSON.parse(atob(token.split('.')[1]));
        APP_STATE.currentUser = {
            id: decoded.user_id,
            email: decoded.email
        };
        await fetchBills();
        showApp();
    } else {
        showAuthContainer();
    }

    // Event listeners for autocomplete
    const customerNameInput = safeGetElement('customer-name', 'id');
    if (customerNameInput) {
        customerNameInput.addEventListener('input', (e) => {
            handleAutocomplete(e, 'customer-autocomplete', 'customer');
        });
    } else {
        console.warn('⚠️ CUSTOMER NAME INPUT NOT FOUND FOR EVENT LISTENER');
    }

    const companyNameInput = safeGetElement('company-name', 'id');
    if (companyNameInput) {
        companyNameInput.addEventListener('input', (e) => {
            handleAutocomplete(e, 'company-autocomplete', 'company');
        });
    } else {
        console.warn('⚠️ COMPANY NAME INPUT NOT FOUND FOR EVENT LISTENER');
    }

    // Search filters
    const filterCompanyInput = safeGetElement('filter-company', 'id');
    if (filterCompanyInput) {
        filterCompanyInput.addEventListener('input', () => {
            const filterCustomer = safeGetElement('filter-customer', 'id');
            if ((filterCustomer && filterCustomer.value) || (filterCompanyInput && filterCompanyInput.value)) {
                applyFilters();
            }
        });
    } else {
        console.warn('⚠️ FILTER COMPANY INPUT NOT FOUND FOR EVENT LISTENER');
    }

    const filterCustomerInput = safeGetElement('filter-customer', 'id');
    if (filterCustomerInput) {
        filterCustomerInput.addEventListener('input', () => {
            if ((filterCustomerInput && filterCustomerInput.value) || (filterCompanyInput && filterCompanyInput.value)) {
                applyFilters();
            }
        });
    } else {
        console.warn('⚠️ FILTER CUSTOMER INPUT NOT FOUND FOR EVENT LISTENER');
    }

    // Initialize billing page
    addBillItem();
});

/* ========================================
   Authentication Functions
   ======================================== */

function showRegister(e) {
    if (e) e.preventDefault();
    console.log('📄 SWITCH TO REGISTER PAGE');
    
    const loginPage = safeGetElement('login-page', 'id');
    const registerPage = safeGetElement('register-page', 'id');
    const forgotPage = safeGetElement('forgot-page', 'id');
    
    if (!registerPage) {
        console.error('❌ REGISTER PAGE NOT FOUND - CANNOT SWITCH');
        return;
    }
    
    if (loginPage) loginPage.classList.remove('active');
    if (forgotPage) forgotPage.classList.remove('active');
    registerPage.classList.add('active');
    
    clearFormErrors();
}

function showLogin(e) {
    if (e) e.preventDefault();
    console.log('📄 SWITCH TO LOGIN PAGE');
    
    const loginPage = safeGetElement('login-page', 'id');
    const registerPage = safeGetElement('register-page', 'id');
    const forgotPage = safeGetElement('forgot-page', 'id');
    
    if (!loginPage) {
        console.error('❌ LOGIN PAGE NOT FOUND - CANNOT SWITCH');
        return;
    }
    
    if (registerPage) registerPage.classList.remove('active');
    if (forgotPage) forgotPage.classList.remove('active');
    loginPage.classList.add('active');
    
    clearFormErrors();
}

async function handleLogin(e) {
    e.preventDefault();

    const emailInput = safeGetElement('login-email', 'id');
    const passwordInput = safeGetElement('login-password', 'id');

    if (!emailInput || !passwordInput) {
        console.error('❌ LOGIN FORM INPUTS NOT FOUND');
        showToast('Login form not found', 'error');
        return;
    }

    const email = emailInput.value.trim();
    const password = passwordInput.value;

    // Clear previous errors
    clearFormErrors();

    // Validation
    let hasError = false;

    if (!email) {
        showError('login-email-error', 'Email is required');
        hasError = true;
    } else if (!validateEmail(email)) {
        showError('login-email-error', 'Please enter a valid email');
        hasError = true;
    }

    if (!password) {
        showError('login-password-error', 'Password is required');
        hasError = true;
    }

    if (hasError) {
        return;
    }

    try {
        console.log('🔐 LOGIN REQUEST:', { email, password: '***' });
        const response = await fetch(`${API_BASE_URL}/login`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ email, password })
        });

        const data = await response.json();
        console.log('🔐 LOGIN RESPONSE:', { status: response.status, data });

        if (!response.ok) {
            console.warn('❌ LOGIN FAILED:', data.error);
            showError('login-password-error', data.error || 'Login failed');
            showToast(data.error || 'Invalid credentials', 'error');
            return;
        }

        console.log('✅ LOGIN SUCCESS:', data.user.email);
        // Login successful
        loginUser(data.user, data.token);
    } catch (error) {
        console.error('❌ LOGIN NETWORK ERROR:', error);
        showError('login-password-error', 'Network error. Please try again.');
        showToast('Network error: ' + error.message, 'error');
    }
}

async function handleRegister(e) {
    e.preventDefault();

    const emailInput = safeGetElement('register-email', 'id');
    const passwordInput = safeGetElement('register-password', 'id');
    const confirmInput = safeGetElement('register-confirm', 'id');

    if (!emailInput || !passwordInput || !confirmInput) {
        console.error('❌ REGISTER FORM INPUTS NOT FOUND');
        showToast('Register form not found', 'error');
        return;
    }

    const email = emailInput.value.trim();
    const password = passwordInput.value;
    const confirmPassword = confirmInput.value;

    // Clear previous errors
    clearFormErrors();

    // Validation
    let hasError = false;

    if (!email) {
        showError('register-email-error', 'Email is required');
        hasError = true;
    } else if (!validateEmail(email)) {
        showError('register-email-error', 'Please enter a valid email');
        hasError = true;
    }

    if (!password) {
        showError('register-password-error', 'Password is required');
        hasError = true;
    } else if (password.length < 6) {
        showError('register-password-error', 'Password must be at least 6 characters');
        hasError = true;
    }

    if (!confirmPassword) {
        showError('register-confirm-error', 'Please confirm your password');
        hasError = true;
    } else if (password !== confirmPassword) {
        showError('register-confirm-error', 'Passwords do not match');
        hasError = true;
    }

    if (hasError) {
        return;
    }

    try {
        console.log('📝 SIGNUP REQUEST:', { email, password: '***' });
        const response = await fetch(`${API_BASE_URL}/signup`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ email, password })
        });

        const data = await response.json();
        console.log('📝 SIGNUP RESPONSE:', { status: response.status, data });

        if (!response.ok) {
            console.warn('❌ SIGNUP FAILED:', data.error);
            showError('register-email-error', data.error || 'Signup failed');
            showToast(data.error || 'Signup failed', 'error');
            return;
        }

        console.log('✅ SIGNUP SUCCESS:', data.user.email);
        showToast('Account created successfully! Please login.', 'success');
        setTimeout(() => {
            showLogin({ preventDefault: () => {} });
        }, 1500);
    } catch (error) {
        console.error('❌ SIGNUP NETWORK ERROR:', error);
        showError('register-email-error', 'Network error');
        showToast('Network error: ' + error.message, 'error');
    }
}

function showForgotPassword(e) {
    if (e) e.preventDefault();
    console.log('📄 SWITCH TO FORGOT PASSWORD PAGE');
    
    const loginPage = safeGetElement('login-page', 'id');
    const registerPage = safeGetElement('register-page', 'id');
    const forgotPage = safeGetElement('forgot-page', 'id');
    
    if (!forgotPage) {
        console.error('❌ FORGOT PASSWORD PAGE NOT FOUND - CANNOT SWITCH');
        return;
    }
    
    if (loginPage) loginPage.classList.remove('active');
    if (registerPage) registerPage.classList.remove('active');
    forgotPage.classList.add('active');
    
    clearFormErrors();
}

async function handleReset(e) {
    e.preventDefault();

    const emailInput = safeGetElement('reset-email', 'id');
    const passwordInput = safeGetElement('reset-password', 'id');

    if (!emailInput || !passwordInput) {
        console.error('❌ RESET FORM INPUTS NOT FOUND');
        showToast('Reset form not found', 'error');
        return;
    }

    const email = emailInput.value.trim();
    const password = passwordInput.value;

    // Clear previous errors
    clearFormErrors();

    // Validation
    let hasError = false;

    if (!email) {
        showError('reset-email-error', 'Email is required');
        hasError = true;
    } else if (!validateEmail(email)) {
        showError('reset-email-error', 'Please enter a valid email');
        hasError = true;
    }

    if (!password) {
        showError('reset-password-error', 'Password is required');
        hasError = true;
    } else if (password.length < 6) {
        showError('reset-password-error', 'Password must be at least 6 characters');
        hasError = true;
    }

    if (hasError) {
        return;
    }

    try {
        console.log('🔑 RESET PASSWORD REQUEST:', { email, password: '***' });
        const response = await fetch(`${API_BASE_URL}/reset-password`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ email, password })
        });

        const data = await response.json();
        console.log('🔑 RESET PASSWORD RESPONSE:', { status: response.status, data });

        if (!response.ok) {
            console.warn('❌ RESET PASSWORD FAILED:', data.error);
            showError('reset-email-error', data.error || 'Reset failed');
            showToast(data.error || 'Failed to reset password', 'error');
            return;
        }

        console.log('✅ RESET PASSWORD SUCCESS');
        showToast('Password reset successfully! Please login.', 'success');
        setTimeout(() => {
            showLogin({ preventDefault: () => {} });
        }, 1500);
    } catch (error) {
        console.error('❌ RESET PASSWORD NETWORK ERROR:', error);
        showError('reset-email-error', 'Network error');
        showToast('Network error: ' + error.message, 'error');
    }
}

async function loginUser(user, token) {
    APP_STATE.currentUser = user;
    APP_STATE.authToken = token;
    localStorage.setItem('lune_auth_token', token);
    showToast(`Welcome, ${user.email}!`, 'success');
    await fetchBills();
    setTimeout(() => {
        showApp();
    }, 1000);
}

function handleLogout() {
    if (confirm('Are you sure you want to logout?')) {
        APP_STATE.currentUser = null;
        APP_STATE.authToken = null;
        APP_STATE.bills = [];
        APP_STATE.currentBill = null;
        localStorage.removeItem('lune_auth_token');
        showAuthContainer();
        showToast('Logged out successfully', 'success');
    }
}

/* ========================================
   UI Navigation
   ======================================== */

function showAuthContainer() {
    console.log('🔐 SHOW AUTH CONTAINER');
    
    const authContainer = safeGetElement('auth-container', 'id');
    const appContainer = safeGetElement('app-container', 'id');
    const loginPage = safeGetElement('login-page', 'id');
    const registerPage = safeGetElement('register-page', 'id');
    const forgotPage = safeGetElement('forgot-page', 'id');
    
    if (!authContainer) {
        console.error('❌ AUTH CONTAINER NOT FOUND - CANNOT SHOW AUTH');
        return;
    }
    
    // Show auth, hide app
    authContainer.classList.remove('hidden');
    if (appContainer) appContainer.classList.add('hidden');
    
    // Show login page, hide others
    if (loginPage) loginPage.classList.add('active');
    if (registerPage) registerPage.classList.remove('active');
    if (forgotPage) forgotPage.classList.remove('active');
    
    clearFormErrors();

    // Clear all form inputs
    const loginForm = safeGetElement('login-form', 'id');
    const registerForm = safeGetElement('register-form', 'id');
    const resetForm = safeGetElement('reset-form', 'id');
    
    if (loginForm) {
        try {
            loginForm.reset();
        } catch (e) {
            console.warn('⚠️ COULD NOT RESET LOGIN FORM:', e);
        }
    }
    if (registerForm) {
        try {
            registerForm.reset();
        } catch (e) {
            console.warn('⚠️ COULD NOT RESET REGISTER FORM:', e);
        }
    }
    if (resetForm) {
        try {
            resetForm.reset();
        } catch (e) {
            console.warn('⚠️ COULD NOT RESET PASSWORD FORM:', e);
        }
    }
}

function showApp() {
    console.log('✅ SHOW APP CONTAINER');
    
    const authContainer = safeGetElement('auth-container', 'id');
    const appContainer = safeGetElement('app-container', 'id');
    
    if (!appContainer) {
        console.error('❌ APP CONTAINER NOT FOUND - CANNOT SHOW APP');
        return;
    }
    
    // Hide auth, show app
    if (authContainer) authContainer.classList.add('hidden');
    appContainer.classList.remove('hidden');

    // Update user info in sidebar
    if (APP_STATE.currentUser && APP_STATE.currentUser.email) {
        const userAvatar = safeGetElement('user-avatar', 'id');
        const userEmail = safeGetElement('user-email', 'id');
        
        if (userAvatar) {
            try {
                userAvatar.textContent = APP_STATE.currentUser.email[0].toUpperCase();
            } catch (e) {
                console.warn('⚠️ COULD NOT UPDATE USER AVATAR:', e);
            }
        }
        if (userEmail) {
            try {
                userEmail.textContent = APP_STATE.currentUser.email;
            } catch (e) {
                console.warn('⚠️ COULD NOT UPDATE USER EMAIL:', e);
            }
        }
    } else {
        console.warn('⚠️ USER INFO NOT AVAILABLE');
    }

    // Navigate to billing page by default
    navigateTo('billing');
}

function navigateTo(page) {
    console.log(`📍 NAVIGATE TO: ${page}`);
    
    // Hide all pages
    const pageElements = document.querySelectorAll('.page');
    const navItems = document.querySelectorAll('.nav-item');
    
    if (pageElements && pageElements.length > 0) {
        pageElements.forEach(p => p.classList.remove('active'));
    } else {
        console.warn('⚠️ NO PAGE ELEMENTS FOUND');
    }
    
    if (navItems && navItems.length > 0) {
        navItems.forEach(item => item.classList.remove('active'));
    } else {
        console.warn('⚠️ NO NAV ITEMS FOUND');
    }

    // Show selected page
    safeAddClass(`${page}-page`, 'active', 'id');
    safeAddClass(`[data-page="${page}"]`, 'active', 'query');

    // Reset states
    if (page === 'billing') {
        APP_STATE.currentBill = null;
        loadBillingPage();
    } else if (page === 'history') {
        loadHistoryPage();
    }
}

/* ========================================
   Billing Page Functions
   ======================================== */

function loadBillingPage() {
    // Clear inputs
    const customerNameInput = safeGetElement('customer-name', 'id');
    if (customerNameInput) {
        customerNameInput.value = '';
    } else {
        console.warn('⚠️ CUSTOMER NAME INPUT NOT FOUND');
    }

    const companyNameInput = safeGetElement('company-name', 'id');
    if (companyNameInput) {
        companyNameInput.value = '';
    } else {
        console.warn('⚠️ COMPANY NAME INPUT NOT FOUND');
    }

    // Reset items table
    const itemsTbody = safeGetElement('items-tbody', 'id');
    if (itemsTbody) {
        itemsTbody.innerHTML = '';
        addBillItem();
    } else {
        console.warn('⚠️ ITEMS TABLE BODY NOT FOUND');
    }

    // Update totals
    updateBillTotals();
}

function addBillItem() {
    const tbody = safeGetElement('items-tbody', 'id');
    if (!tbody) {
        console.error('❌ ITEMS TABLE BODY NOT FOUND - CANNOT ADD ITEM');
        return;
    }

    const rowIndex = tbody.children.length;

    const row = document.createElement('tr');
    row.innerHTML = `
        <td>
            <input type="text" class="item-product" placeholder="Product name" data-row="${rowIndex}">
        </td>
        <td>
            <input type="number" class="item-qty" placeholder="0" value="1" min="0" step="0.01" data-row="${rowIndex}">
        </td>
        <td>
            <select class="item-unit" data-row="${rowIndex}">
                <option value="kg">kg</option>
                <option value="grams">grams</option>
                <option value="pcs">pcs</option>
                <option value="ltr">ltr</option>
                <option value="nos">nos</option>
            </select>
        </td>
        <td>
            <input type="number" class="item-price" placeholder="0.00" value="0" min="0" step="0.01" data-row="${rowIndex}">
        </td>
        <td>
            <input type="number" class="cgst" placeholder="9" value="9" min="0" max="100" step="0.01" data-row="${rowIndex}">
        </td>
        <td>
            <input type="number" class="sgst" placeholder="9" value="9" min="0" max="100" step="0.01" data-row="${rowIndex}">
        </td>
        <td>
            <span class="item-amount" data-row="${rowIndex}">0.00</span>
        </td>
        <td>
            <button class="btn-danger" onclick="removeBillItem(${rowIndex})" style="padding: 0.375rem 0.75rem; font-size: 0.75rem;">Remove</button>
        </td>
    `;

    tbody.appendChild(row);

    // Add event listeners to calculate
    row.querySelectorAll('input[type="number"], select').forEach(input => {
        input.addEventListener('change', updateBillTotals);
        input.addEventListener('input', updateBillTotals);
    });
}

function removeBillItem(rowIndex) {
    const tbody = safeGetElement('items-tbody', 'id');
    if (!tbody) {
        console.error('❌ ITEMS TABLE BODY NOT FOUND - CANNOT REMOVE ITEM');
        return;
    }

    if (tbody.children.length > 1) {
        tbody.children[rowIndex].remove();
        updateBillTotals();
    } else {
        showToast('You must have at least one item', 'warning');
    }
}

function updateBillTotals() {
    const itemsTbody = safeGetElement('items-tbody', 'id');
    if (!itemsTbody) {
        console.warn('⚠️ ITEMS TABLE BODY NOT FOUND - CANNOT UPDATE TOTALS');
        return;
    }

    const rows = itemsTbody.querySelectorAll('tr');
    let subtotal = 0;
    let totalCGST = 0;
    let totalSGST = 0;

    rows.forEach((row, index) => {
        // Parse values cleanly - handle empty inputs as 0
        const qtyValue = row.querySelector('.item-qty').value.trim();
        const priceValue = row.querySelector('.item-price').value.trim();
        const cgstValue = row.querySelector('.cgst').value.trim();
        const sgstValue = row.querySelector('.sgst').value.trim();

        const qty = qtyValue === '' ? 0 : Number(qtyValue);
        const price = priceValue === '' ? 0 : Number(priceValue);
        const cgstPercent = cgstValue === '' ? 0 : Number(cgstValue);
        const sgstPercent = sgstValue === '' ? 0 : Number(sgstValue);

        // Fresh calculation from current input values
        const amount = qty * price;
        const cgst = (amount * cgstPercent) / 100;
        const sgst = (amount * sgstPercent) / 100;

        row.querySelector('.item-amount').textContent = amount.toFixed(2);

        subtotal += amount;
        totalCGST += cgst;
        totalSGST += sgst;
    });

    const totalGST = totalCGST + totalSGST;
    const grandTotal = subtotal + totalGST;

    const subtotalElement = safeGetElement('subtotal', 'id');
    if (subtotalElement) subtotalElement.textContent = subtotal.toFixed(2);

    const cgstElement = safeGetElement('cgst-total', 'id');
    if (cgstElement) cgstElement.textContent = totalCGST.toFixed(2);

    const sgstElement = safeGetElement('sgst-total', 'id');
    if (sgstElement) sgstElement.textContent = totalSGST.toFixed(2);

    const grandTotalElement = safeGetElement('grand-total', 'id');
    if (grandTotalElement) grandTotalElement.textContent = grandTotal.toFixed(2);

    // Update current bill state
    APP_STATE.currentBill = {
        subtotal: subtotal.toFixed(2),
        gstTotal: totalGST.toFixed(2),
        cgst: totalCGST.toFixed(2),
        sgst: totalSGST.toFixed(2),
        grandTotal: grandTotal.toFixed(2),
    };
}

async function saveDraft() {
    const customerNameInput = safeGetElement('customer-name', 'id');
    const companyNameInput = safeGetElement('company-name', 'id');
    
    if (!customerNameInput || !companyNameInput) {
        console.error('❌ FORM INPUTS NOT FOUND');
        showToast('Form inputs not found', 'error');
        return;
    }

    const customer = customerNameInput.value.trim();
    const company = companyNameInput.value.trim();

    if (!customer || !company) {
        showToast('Please enter customer and company names', 'warning');
        return;
    }

    const itemsTbody = safeGetElement('items-tbody', 'id');
    if (!itemsTbody) {
        console.error('❌ ITEMS TABLE NOT FOUND');
        showToast('Items table not found', 'error');
        return;
    }

    const items = [];
    itemsTbody.querySelectorAll('tr').forEach(row => {
        const cgstPercent = parseFloat(row.querySelector('.cgst').value) || 0;
        const sgstPercent = parseFloat(row.querySelector('.sgst').value) || 0;
        const item = {
            product: row.querySelector('.item-product').value,
            qty: parseFloat(row.querySelector('.item-qty').value) || 0,
            unit: row.querySelector('.item-unit').value,
            price: parseFloat(row.querySelector('.item-price').value) || 0,
            gst: cgstPercent + sgstPercent,  // Total GST = CGST + SGST
            cgst: cgstPercent,
            sgst: sgstPercent,
            amount: parseFloat(row.querySelector('.item-amount').textContent) || 0,
        };
        items.push(item);
    });

    const subtotalElement = safeGetElement('subtotal', 'id');
    const cgstElement = safeGetElement('cgst-total', 'id');
    const sgstElement = safeGetElement('sgst-total', 'id');
    const grandTotalElement = safeGetElement('grand-total', 'id');

    const cgst = cgstElement ? parseFloat(cgstElement.textContent) : 0;
    const sgst = sgstElement ? parseFloat(sgstElement.textContent) : 0;
    const gstTotal = cgst + sgst;

    const bill = {
        invoiceNumber: generateInvoiceNumber(),
        customer,
        company,
        items,
        subtotal: subtotalElement ? parseFloat(subtotalElement.textContent) : 0,
        gstTotal: gstTotal,
        cgst: cgst,
        sgst: sgst,
        grandTotal: grandTotalElement ? parseFloat(grandTotalElement.textContent) : 0,
        date: new Date().toISOString().split('T')[0],
    };

    try {
        console.log('💾 SAVE DRAFT REQUEST:', bill);
        const response = await fetch(`${API_BASE_URL}/bills`, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'Authorization': `Bearer ${APP_STATE.authToken}`
            },
            body: JSON.stringify(bill)
        });

        const data = await response.json();
        console.log('💾 SAVE DRAFT RESPONSE:', { status: response.status, data });

        if (!response.ok) {
            console.warn('❌ SAVE DRAFT FAILED:', data.error);
            showToast(data.error || 'Failed to save draft', 'error');
            return;
        }

        console.log('✅ SAVE DRAFT SUCCESS:', data.bill_id);
        showToast('Draft saved successfully', 'success');
        await fetchBills();
    } catch (error) {
        console.error('❌ SAVE DRAFT NETWORK ERROR:', error);
        showToast('Error: ' + error.message, 'error');
    }
}

async function generateInvoice() {
    const customerNameInput = safeGetElement('customer-name', 'id');
    const companyNameInput = safeGetElement('company-name', 'id');
    const customerGSTInput = safeGetElement('customerGST', 'id');
    
    if (!customerNameInput || !companyNameInput) {
        console.error('❌ FORM INPUTS NOT FOUND');
        showToast('Form inputs not found', 'error');
        return;
    }

    const customer = customerNameInput.value.trim();
    const company = companyNameInput.value.trim();
    const customerGST = customerGSTInput ? customerGSTInput.value.trim() : '';

    // Fetch our GST number
    const ourGSTInput = safeGetElement('ourGST', 'id');
    const ourGST = ourGSTInput ? ourGSTInput.value.trim() : '';

    // Fetch additional invoice details
    const invoiceDateInput = safeGetElement('invoiceDate', 'id');
    const dueDateInput = safeGetElement('dueDate', 'id');
    const orderNoInput = safeGetElement('orderNo', 'id');
    const dcNoInput = safeGetElement('dcNo', 'id');
    const sacCodeInput = safeGetElement('sacCode', 'id');
    const paymentTermsInput = safeGetElement('paymentTerms', 'id');

    const invoiceDate = invoiceDateInput?.value?.trim() || '';
    const dueDate = dueDateInput?.value?.trim() || '';
    const orderNo = orderNoInput?.value?.trim() || '';
    const dcNo = dcNoInput?.value?.trim() || '';
    const sacCode = sacCodeInput?.value?.trim() || '';
    const paymentTerms = paymentTermsInput?.value?.trim() || '';

    console.log('📋 DEBUG - Customer GST Input Element:', customerGSTInput);
    console.log('📋 DEBUG - Customer GST Value:', customerGST);
    console.log('📋 DEBUG - Our GST:', ourGST);
    console.log('📋 DEBUG - Additional Invoice Fields:', { invoiceDate, dueDate, orderNo, dcNo, sacCode, paymentTerms });

    if (!customer || !company) {
        showToast('Please enter customer and company names', 'warning');
        return;
    }

    const itemsTbody = safeGetElement('items-tbody', 'id');
    if (!itemsTbody) {
        console.error('❌ ITEMS TABLE NOT FOUND');
        showToast('Items table not found', 'error');
        return;
    }

    const items = [];
    itemsTbody.querySelectorAll('tr').forEach(row => {
        const qtyValue = row.querySelector('.item-qty').value.trim();
        const priceValue = row.querySelector('.item-price').value.trim();
        const cgstValue = row.querySelector('.cgst').value.trim();
        const sgstValue = row.querySelector('.sgst').value.trim();

        const qty = qtyValue === '' ? 0 : Number(qtyValue);
        const price = priceValue === '' ? 0 : Number(priceValue);
        const cgstPercent = cgstValue === '' ? 0 : Number(cgstValue);
        const sgstPercent = sgstValue === '' ? 0 : Number(sgstValue);

        // Fresh calculation of amount
        const amount = qty * price;

        const item = {
            product: row.querySelector('.item-product').value,
            qty: qty,
            unit: row.querySelector('.item-unit').value,
            price: price,
            gst: cgstPercent + sgstPercent,  // Total GST = CGST + SGST
            cgst: cgstPercent,
            sgst: sgstPercent,
            amount: amount,
        };
        if (item.product && item.qty > 0 && item.price > 0) {
            items.push(item);
        }
    });

    if (items.length === 0) {
        showToast('Please add at least one item with product and price', 'warning');
        return;
    }

    const subtotalElement = safeGetElement('subtotal', 'id');
    const cgstElement = safeGetElement('cgst-total', 'id');
    const sgstElement = safeGetElement('sgst-total', 'id');
    const grandTotalElement = safeGetElement('grand-total', 'id');

    const cgst = cgstElement ? parseFloat(cgstElement.textContent) : 0;
    const sgst = sgstElement ? parseFloat(sgstElement.textContent) : 0;
    const gstTotal = cgst + sgst;  // Total GST = CGST + SGST

    const bill = {
        invoiceNumber: generateInvoiceNumber(),
        customer,
        company,
        customerGST,
        ourGST,
        invoiceDate: invoiceDate || new Date().toISOString().split('T')[0],
        dueDate,
        orderNo,
        dcNo,
        sacCode,
        paymentTerms,
        items,
        subtotal: subtotalElement ? parseFloat(subtotalElement.textContent) : 0,
        gstTotal,
        cgst,
        sgst,
        grandTotal: grandTotalElement ? parseFloat(grandTotalElement.textContent) : 0,
        date: new Date().toISOString().split('T')[0],
    };

    try {
        console.log('📋 GENERATE INVOICE REQUEST:', bill);
        const response = await fetch(`${API_BASE_URL}/bills`, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'Authorization': `Bearer ${APP_STATE.authToken}`
            },
            body: JSON.stringify(bill)
        });

        const data = await response.json();
        console.log('📋 GENERATE INVOICE RESPONSE:', { status: response.status, data });

        if (!response.ok) {
            console.warn('❌ GENERATE INVOICE FAILED:', data.error);
            showToast(data.error || 'Failed to generate invoice', 'error');
            return;
        }

        console.log('✅ GENERATE INVOICE SUCCESS:', data.bill_id);
        APP_STATE.currentBill = { ...bill, _id: data.bill_id };
        showInvoicePreview(APP_STATE.currentBill);
        showToast('Invoice generated successfully', 'success');
        await fetchBills();
    } catch (error) {
        console.error('❌ GENERATE INVOICE NETWORK ERROR:', error);
        showToast('Error: ' + error.message, 'error');
    }
}

function generateInvoiceNumber() {
    const date = new Date();
    const dateStr = date.toISOString().slice(0, 10).replace(/-/g, '');
    const randomNum = Math.floor(Math.random() * 10000).toString().padStart(4, '0');
    return `INV-${dateStr}-${randomNum}`;
}

/* ========================================
   Invoice Functions
   ======================================== */

function showInvoicePreview(bill) {
    const invoiceContainer = safeGetElement('invoice-container', 'id');
    if (!invoiceContainer) {
        console.error('❌ INVOICE CONTAINER NOT FOUND');
        showToast('Invoice container not found', 'error');
        return;
    }

    const itemsHTML = bill.items.map(item => `
        <tr>
            <td>${escapeHtml(item.product)}</td>
            <td style="text-align: center;">${Math.floor(item.qty)}</td>
            <td style="text-align: center;">${item.unit}</td>
            <td style="text-align: center;">₹ ${item.price.toFixed(2)}</td>
            <td style="text-align: center;">${(item.cgst || 0).toFixed(2)}%</td>
            <td style="text-align: center;">${(item.sgst || 0).toFixed(2)}%</td>
            <td style="text-align: right;">₹ ${item.amount.toFixed(2)}</td>
        </tr>
    `).join('');

    const customerName = bill.customer || bill.customerName;
    const companyName = bill.company || bill.companyName;
    const customerGST = bill.customerGST || '';
    const ourGST = bill.ourGST || '';
    const customerGSTDisplay = customerGST ? `<p>Customer GST No: ${escapeHtml(customerGST)}</p>` : '';
    const companyGSTDisplay = ourGST ? `<p>Company GST No: ${escapeHtml(ourGST)}</p>` : '';
    
    // Extract additional invoice fields with conditional rendering
    const invoiceDate = bill.invoiceDate || '';
    const dueDate = bill.dueDate || '';
    const orderNo = bill.orderNo || '';
    const dcNo = bill.dcNo || '';
    const sacCode = bill.sacCode || '';
    const paymentTerms = bill.paymentTerms || '';

    console.log('📋 DEBUG - showInvoicePreview Bill Object:', bill);
    console.log('📋 DEBUG - Additional Fields:', { invoiceDate, dueDate, orderNo, dcNo, sacCode, paymentTerms, ourGST });

    const invoiceDetailsHTML = `
        ${invoiceDate || dueDate || orderNo || dcNo || sacCode || paymentTerms ? `
        <div style="display: grid; grid-template-columns: 1fr 1fr 1fr; gap: 2rem; margin-bottom: 2rem;">
            ${invoiceDate ? `<div><div style="font-weight: 600; font-size: 0.85rem; color: var(--color-text-light); margin-bottom: 0.25rem;">Invoice Date</div><div>${invoiceDate}</div></div>` : ''}
            ${dueDate ? `<div><div style="font-weight: 600; font-size: 0.85rem; color: var(--color-text-light); margin-bottom: 0.25rem;">Due Date</div><div>${dueDate}</div></div>` : ''}
            ${orderNo ? `<div><div style="font-weight: 600; font-size: 0.85rem; color: var(--color-text-light); margin-bottom: 0.25rem;">Order No</div><div>${escapeHtml(orderNo)}</div></div>` : ''}
            ${dcNo ? `<div><div style="font-weight: 600; font-size: 0.85rem; color: var(--color-text-light); margin-bottom: 0.25rem;">DC No</div><div>${escapeHtml(dcNo)}</div></div>` : ''}
            ${sacCode ? `<div><div style="font-weight: 600; font-size: 0.85rem; color: var(--color-text-light); margin-bottom: 0.25rem;">SAC Code</div><div>${escapeHtml(sacCode)}</div></div>` : ''}
            ${paymentTerms ? `<div><div style="font-weight: 600; font-size: 0.85rem; color: var(--color-text-light); margin-bottom: 0.25rem;">Payment Terms</div><div>${escapeHtml(paymentTerms)}</div></div>` : ''}
        </div>
        ` : ''}
    `;

    invoiceContainer.innerHTML = `
        <div class="invoice-header">
            <div class="invoice-logo">
                <img src="assets/logo.svg" alt="LUNE Logo" style="max-width: 100%; height: auto;">
            </div>
            <div class="invoice-number">
                <div class="invoice-number-label">Invoice #</div>
                <div class="invoice-number-value">${bill.invoiceNumber}</div>
            </div>
        </div>

        <div style="display: grid; grid-template-columns: 1fr 1fr; gap: 3rem; margin-bottom: 3rem;">
            <div class="invoice-section">
                <div class="invoice-section-title">From</div>
                <div class="invoice-section-content">
                    <p><strong>Madras Heat Treaters</strong></p>
                    <p>Metal Heat Treating Service</p>
                    ${companyGSTDisplay}
                </div>
            </div>

            <div class="invoice-section">
                <div class="invoice-section-title">Bill To</div>
                <div class="invoice-section-content">
                    <p><strong>${escapeHtml(customerName)}</strong></p>
                    <p>${escapeHtml(companyName)}</p>
                    ${customerGSTDisplay}
                </div>
            </div>
        </div>

        ${invoiceDetailsHTML}

        <div class="invoice-items">
            <table>
                <thead>
                    <tr>
                        <th>Item Description</th>
                        <th style="text-align: center;">Qty</th>
                        <th style="text-align: center;">Unit</th>
                        <th style="text-align: center;">Price</th>
                        <th style="text-align: center;">CGST %</th>
                        <th style="text-align: center;">SGST %</th>
                        <th style="text-align: right;">Amount</th>
                    </tr>
                </thead>
                <tbody>
                    ${itemsHTML}
                </tbody>
            </table>
        </div>

        <div class="invoice-totals">
            <div class="invoice-totals-table">
                <div class="row">
                    <span>Subtotal:</span>
                    <span>₹ ${bill.subtotal.toFixed(2)}</span>
                </div>
                <div class="row">
                    <span>CGST:</span>
                    <span>₹ ${(bill.cgst || 0).toFixed(2)}</span>
                </div>
                <div class="row">
                    <span>SGST:</span>
                    <span>₹ ${(bill.sgst || 0).toFixed(2)}</span>
                </div>
                <div class="row grand-total">
                    <span>Grand Total:</span>
                    <span>₹ ${bill.grandTotal.toFixed(2)}</span>
                </div>
            </div>
        </div>

        <div style="margin-top: 2rem; padding-top: 1rem; border-top: 1px solid var(--color-border); text-align: left;">
            <p style="margin: 0; font-size: 0.9rem; color: var(--color-text-light); font-weight: 500;">Amount in Words:</p>
            <p style="margin: 0.5rem 0 0 0; font-size: 0.95rem; font-weight: 600;">${numberToIndianWords(bill.grandTotal)}</p>
        </div>

        <div style="margin-top: 4rem; padding-top: 2rem; text-align: center; border-top: 1px solid var(--color-border);">
            <p style="margin: 0; font-size: 0.85rem; color: var(--color-text-light); font-style: italic;">This is a Computer Generated Bill does not require any Signatory</p>
            <p style="margin: 1rem 0 0 0; font-size: 0.8rem; color: var(--color-text-light);">Powered by LUNE</p>
        </div>
    `;

    navigateTo('invoice');
}

function printInvoice() {
    window.print();
}

function downloadInvoicePDF() {
    if (!APP_STATE.currentBill) {
        showToast('No invoice to download', 'warning');
        return;
    }

    const bill = APP_STATE.currentBill;

    // Use html2canvas and jsPDF
    const element = safeGetElement('invoice-container', 'id');

    if (!element) {
        console.error('❌ INVOICE CONTAINER NOT FOUND - CANNOT DOWNLOAD PDF');
        showToast('Invoice container not found', 'error');
        return;
    }

    html2canvas(element, {
        scale: 2,
        useCORS: true,
        logging: false,
    }).then(canvas => {
        const { jsPDF } = window.jspdf;
        const pdf = new jsPDF({
            orientation: 'portrait',
            unit: 'mm',
            format: 'a4',
        });

        const imgData = canvas.toDataURL('image/png');
        const pageWidth = pdf.internal.pageSize.getWidth();
        const pageHeight = pdf.internal.pageSize.getHeight();
        const imgWidth = pageWidth - 20;
        const imgHeight = (canvas.height * imgWidth) / canvas.width;

        let heightLeft = imgHeight;
        let position = 10;

        pdf.addImage(imgData, 'PNG', 10, position, imgWidth, imgHeight);
        heightLeft -= pageHeight - 20;

        while (heightLeft >= 0) {
            position = heightLeft - imgHeight;
            pdf.addPage();
            pdf.addImage(imgData, 'PNG', 10, position, imgWidth, imgHeight);
            heightLeft -= pageHeight;
        }

        pdf.save(`${bill.invoiceNumber}.pdf`);
        showToast('PDF downloaded successfully', 'success');
    });
}

/* ========================================
   History & Search Functions
   ======================================== */

async function loadHistoryPage() {
    await fetchBills();
    displayBills(APP_STATE.bills);
}

async function fetchBills() {
    try {
        console.log('📥 FETCH BILLS REQUEST - Token:', APP_STATE.authToken ? '✓ Present' : '✗ Missing');
        const response = await fetch(`${API_BASE_URL}/bills`, {
            method: 'GET',
            headers: {
                'Authorization': `Bearer ${APP_STATE.authToken}`
            }
        });

        const data = await response.json();
        console.log('📥 FETCH BILLS RESPONSE:', { status: response.status, count: data.bills?.length || 0, data });

        if (!response.ok) {
            console.warn('❌ FETCH BILLS FAILED:', data.error);
            showToast(data.error || 'Failed to fetch bills', 'error');
            return;
        }

        console.log('✅ FETCH BILLS SUCCESS:', data.bills?.length || 0, 'bills loaded');
        APP_STATE.bills = data.bills || [];
    } catch (error) {
        console.error('❌ FETCH BILLS NETWORK ERROR:', error);
        showToast('Error fetching bills: ' + error.message, 'error');
    }
}

function displayBills(bills) {
    const tbody = safeGetElement('history-tbody', 'id');
    const noResults = safeGetElement('no-results', 'id');

    if (!tbody) {
        console.error('❌ HISTORY TABLE BODY NOT FOUND');
        return;
    }

    tbody.innerHTML = '';

    if (bills.length === 0) {
        if (noResults) noResults.style.display = 'block';
        return;
    }

    if (noResults) noResults.style.display = 'none';

    bills.forEach(bill => {
        const row = document.createElement('tr');
        const billId = bill._id || bill.id;
        const customerName = bill.customer || bill.customerName;
        const companyName = bill.company || bill.companyName;
        
        row.innerHTML = `
            <td>${bill.invoiceNumber}</td>
            <td>${bill.date}</td>
            <td>${escapeHtml(companyName)}</td>
            <td>${escapeHtml(customerName)}</td>
            <td>₹ ${parseFloat(bill.grandTotal).toFixed(2)}</td>
            <td>
                <button class="btn-secondary" style="margin-right: 0.5rem;" onclick="viewHistoryInvoice('${billId}')">View</button>
                <button class="btn-primary" style="padding: 0.375rem 0.75rem; font-size: 0.75rem;" onclick="downloadHistoryInvoicePDF('${billId}')">⬇ PDF</button>
            </td>
        `;
        tbody.appendChild(row);
    });
}

async function applyFilters() {
    const filterCompanyInput = safeGetElement('filter-company', 'id');
    const filterCustomerInput = safeGetElement('filter-customer', 'id');

    const company = filterCompanyInput ? filterCompanyInput.value.trim() : '';
    const customer = filterCustomerInput ? filterCustomerInput.value.trim() : '';

    try {
        let url = `${API_BASE_URL}/bills/filter?`;
        if (company) url += `company=${encodeURIComponent(company)}&`;
        if (customer) url += `customer=${encodeURIComponent(customer)}`;

        console.log('🔍 FILTER BILLS REQUEST:', { company, customer, url });
        const response = await fetch(url, {
            method: 'GET',
            headers: {
                'Authorization': `Bearer ${APP_STATE.authToken}`
            }
        });

        const data = await response.json();
        console.log('🔍 FILTER BILLS RESPONSE:', { status: response.status, count: data.bills?.length || 0, data });

        if (!response.ok) {
            console.warn('❌ FILTER BILLS FAILED:', data.error);
            showToast(data.error || 'Failed to filter bills', 'error');
            return;
        }

        console.log('✅ FILTER BILLS SUCCESS:', data.bills?.length || 0, 'bills found');
        displayBills(data.bills || []);
    } catch (error) {
        console.error('❌ FILTER BILLS NETWORK ERROR:', error);
        showToast('Error: ' + error.message, 'error');
    }
}

async function clearFilters() {
    const filterCompany = safeGetElement('filter-company', 'id');
    const filterCustomer = safeGetElement('filter-customer', 'id');
    
    if (filterCompany) {
        filterCompany.value = '';
    } else {
        console.warn('⚠️ FILTER COMPANY INPUT NOT FOUND');
    }
    
    if (filterCustomer) {
        filterCustomer.value = '';
    } else {
        console.warn('⚠️ FILTER CUSTOMER INPUT NOT FOUND');
    }
    
    await loadHistoryPage();
}

function viewHistoryInvoice(billId) {
    const bill = APP_STATE.bills.find(b => b._id === billId || b.id === billId);
    if (bill) {
        APP_STATE.currentBill = bill;
        showInvoicePreview(bill);
    } else {
        showToast('Bill not found', 'error');
    }
}

function downloadHistoryInvoicePDF(billId) {
    const bill = APP_STATE.bills.find(b => b._id === billId || b.id === billId);
    if (bill) {
        APP_STATE.currentBill = bill;
        setTimeout(() => {
            downloadInvoicePDF();
        }, 100);
    } else {
        showToast('Bill not found', 'error');
    }
}

/* ========================================
   Autocomplete Functions
   ======================================== */

async function handleAutocomplete(event, dropdownId, type) {
    const value = event.target.value.trim();
    const dropdown = safeGetElement(dropdownId, 'id');

    if (!dropdown) {
        console.warn(`⚠️ AUTOCOMPLETE DROPDOWN NOT FOUND: ${dropdownId}`);
        return;
    }

    // Close other dropdowns - only one should be open at a time
    const otherDropdownId = type === 'customer' ? 'company-autocomplete' : 'customer-autocomplete';
    const otherDropdown = safeGetElement(otherDropdownId, 'id');
    if (otherDropdown) {
        otherDropdown.classList.remove('active');
    }

    if (!value || value.length < 1) {
        dropdown.classList.remove('active');
        dropdown.innerHTML = '';
        return;
    }

    try {
        let filterType = type === 'customer' ? 'customer' : 'company';
        let url = `${API_BASE_URL}/bills/filter?${filterType}=${encodeURIComponent(value)}`;

        console.log('🔎 AUTOCOMPLETE REQUEST:', { type: filterType, value, url });
        const response = await fetch(url, {
            method: 'GET',
            headers: {
                'Authorization': `Bearer ${APP_STATE.authToken}`
            }
        });

        const data = await response.json();
        console.log('🔎 AUTOCOMPLETE RESPONSE:', { status: response.status, count: data.bills?.length || 0 });

        if (!response.ok) {
            console.warn('❌ AUTOCOMPLETE FAILED:', data.error);
            dropdown.classList.remove('active');
            return;
        }

        // Get unique values from filtered bills
        let suggestions = [];
        if (type === 'customer') {
            suggestions = [...new Set(data.bills.map(bill => bill.customer || bill.customerName).filter(Boolean))];
        } else if (type === 'company') {
            suggestions = [...new Set(data.bills.map(bill => bill.company || bill.companyName).filter(Boolean))];
        }

        console.log('✅ AUTOCOMPLETE SUCCESS:', suggestions.length, 'suggestions');

        if (suggestions.length === 0) {
            dropdown.classList.remove('active');
            dropdown.innerHTML = '';
            return;
        }

        dropdown.innerHTML = suggestions.map(item => `
            <div class="autocomplete-item" onclick="selectAutocomplete('${escapeHtml(item)}', '${type}')">${escapeHtml(item)}</div>
        `).join('');

        dropdown.classList.add('active');
    } catch (error) {
        console.error('❌ AUTOCOMPLETE NETWORK ERROR:', error);
        dropdown.classList.remove('active');
    }
}

function selectAutocomplete(value, type) {
    if (type === 'customer') {
        const customerInput = safeGetElement('customer-name', 'id');
        const customerAuto = safeGetElement('customer-autocomplete', 'id');
        if (customerInput) customerInput.value = value;
        if (customerAuto) {
            customerAuto.classList.remove('active');
            customerAuto.innerHTML = '';
        }
    } else if (type === 'company') {
        const companyInput = safeGetElement('company-name', 'id');
        const companyAuto = safeGetElement('company-autocomplete', 'id');
        if (companyInput) companyInput.value = value;
        if (companyAuto) {
            companyAuto.classList.remove('active');
            companyAuto.innerHTML = '';
        }
    }
}

// Close dropdowns on outside click
document.addEventListener('click', (e) => {
    const customerInput = safeGetElement('customer-name', 'id');
    const companyInput = safeGetElement('company-name', 'id');
    const customerAutocomplete = safeGetElement('customer-autocomplete', 'id');
    const companyAutocomplete = safeGetElement('company-autocomplete', 'id');
    
    // Close customer dropdown if click is outside customer input and dropdown
    if (customerAutocomplete && customerInput) {
        const isClickInsideCustomer = e.target === customerInput || e.target === customerAutocomplete || 
                                      customerInput.contains(e.target) || customerAutocomplete.contains(e.target);
        if (!isClickInsideCustomer) {
            customerAutocomplete.classList.remove('active');
        }
    }
    
    // Close company dropdown if click is outside company input and dropdown
    if (companyAutocomplete && companyInput) {
        const isClickInsideCompany = e.target === companyInput || e.target === companyAutocomplete || 
                                     companyInput.contains(e.target) || companyAutocomplete.contains(e.target);
        if (!isClickInsideCompany) {
            companyAutocomplete.classList.remove('active');
        }
    }
});

/* ========================================
   Toast Notifications
   ======================================== */

function showToast(message, type = 'info') {
    const container = safeGetElement('toast-container', 'id');
    if (!container) {
        console.warn('⚠️ TOAST CONTAINER NOT FOUND');
        console.log(`📬 ${type.toUpperCase()}: ${message}`);
        return;
    }

    const toast = document.createElement('div');
    toast.className = `toast ${type}`;
    toast.textContent = message;

    container.appendChild(toast);

    setTimeout(() => {
        toast.remove();
    }, 3000);
}

/* ========================================
   Form Utilities
   ======================================== */

function validateEmail(email) {
    const re = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
    return re.test(email);
}

function showError(elementId, message) {
    const errorEl = safeGetElement(elementId, 'id');
    if (errorEl) {
        errorEl.textContent = message;
        const inputId = elementId.replace('-error', '');
        const inputEl = safeGetElement(inputId, 'id');
        if (inputEl) {
            inputEl.classList.add('error');
        }
    } else {
        console.warn(`⚠️ ERROR ELEMENT NOT FOUND: ${elementId}`);
    }
}

function clearFormErrors() {
    const errorMessages = document.querySelectorAll('.error-message');
    if (errorMessages && errorMessages.length > 0) {
        errorMessages.forEach(el => {
            el.textContent = '';
        });
    } else {
        console.warn('⚠️ NO ERROR MESSAGE ELEMENTS FOUND');
    }

    const inputs = document.querySelectorAll('input');
    if (inputs && inputs.length > 0) {
        inputs.forEach(el => {
            el.classList.remove('error');
        });
    } else {
        console.warn('⚠️ NO INPUT ELEMENTS FOUND');
    }
}

function escapeHtml(text) {
    const map = {
        '&': '&amp;',
        '<': '&lt;',
        '>': '&gt;',
        '"': '&quot;',
        "'": '&#039;',
    };
    return text.replace(/[&<>"']/g, m => map[m]);
}

/**
 * Convert a number to Indian words (using Crore, Lakh, Thousand system)
 * @param {number} num - The number to convert
 * @returns {string} - The number in words with "Rupees Only"
 */
function numberToIndianWords(num) {
    const ones = ['', 'One', 'Two', 'Three', 'Four', 'Five', 'Six', 'Seven', 'Eight', 'Nine'];
    const tens = ['', '', 'Twenty', 'Thirty', 'Forty', 'Fifty', 'Sixty', 'Seventy', 'Eighty', 'Ninety'];
    const teens = ['Ten', 'Eleven', 'Twelve', 'Thirteen', 'Fourteen', 'Fifteen', 'Sixteen', 'Seventeen', 'Eighteen', 'Nineteen'];

    function convertBelow1000(n) {
        if (n === 0) return '';
        if (n < 10) return ones[n];
        if (n < 20) return teens[n - 10];
        if (n < 100) return tens[Math.floor(n / 10)] + (n % 10 !== 0 ? ' ' + ones[n % 10] : '');
        return ones[Math.floor(n / 100)] + ' Hundred' + (n % 100 !== 0 ? ' ' + convertBelow1000(n % 100) : '');
    }

    // Handle zero
    if (num === 0) return 'Zero Rupees Only';

    // Handle negative
    if (num < 0) return 'Negative ' + numberToIndianWords(-num);

    // Split into integer and decimal parts
    const parts = num.toFixed(2).split('.');
    const integerPart = parseInt(parts[0]);
    const decimalPart = parseInt(parts[1]);

    let words = '';

    // Crore (10,000,000)
    if (integerPart >= 10000000) {
        const crore = Math.floor(integerPart / 10000000);
        words += convertBelow1000(crore) + ' Crore';
        const remainder = integerPart % 10000000;
        if (remainder > 0) words += ' ';
        if (remainder >= 100000) {
            const lakh = Math.floor(remainder / 100000);
            words += convertBelow1000(lakh) + ' Lakh';
            const rem = remainder % 100000;
            if (rem > 0) words += ' ';
            if (rem >= 1000) {
                const thousand = Math.floor(rem / 1000);
                words += convertBelow1000(thousand) + ' Thousand';
                const rem2 = rem % 1000;
                if (rem2 > 0) words += ' ' + convertBelow1000(rem2);
            } else if (rem > 0) {
                words += convertBelow1000(rem);
            }
        } else if (remainder > 0) {
            if (remainder >= 1000) {
                const thousand = Math.floor(remainder / 1000);
                words += convertBelow1000(thousand) + ' Thousand';
                const rem = remainder % 1000;
                if (rem > 0) words += ' ' + convertBelow1000(rem);
            } else {
                words += convertBelow1000(remainder);
            }
        }
    }
    // Lakh (100,000)
    else if (integerPart >= 100000) {
        const lakh = Math.floor(integerPart / 100000);
        words += convertBelow1000(lakh) + ' Lakh';
        const remainder = integerPart % 100000;
        if (remainder > 0) {
            words += ' ';
            if (remainder >= 1000) {
                const thousand = Math.floor(remainder / 1000);
                words += convertBelow1000(thousand) + ' Thousand';
                const rem = remainder % 1000;
                if (rem > 0) words += ' ' + convertBelow1000(rem);
            } else {
                words += convertBelow1000(remainder);
            }
        }
    }
    // Thousand (1,000)
    else if (integerPart >= 1000) {
        const thousand = Math.floor(integerPart / 1000);
        words += convertBelow1000(thousand) + ' Thousand';
        const remainder = integerPart % 1000;
        if (remainder > 0) words += ' ' + convertBelow1000(remainder);
    }
    // Below Thousand
    else {
        words += convertBelow1000(integerPart);
    }

    // Add decimal part if present
    if (decimalPart > 0) {
        words += ' and ' + decimalPart + ' Paise';
    } else {
        words += ' Rupees Only';
    }

    return words;
}

/* ========================================
   Enter Key Support
   ======================================== */

document.addEventListener('DOMContentLoaded', () => {
    const loginPasswordInput = safeGetElement('login-password', 'id');
    if (loginPasswordInput) {
        loginPasswordInput.addEventListener('keypress', (e) => {
            if (e.key === 'Enter') {
                handleLogin(e);
            }
        });
    } else {
        console.warn('⚠️ LOGIN PASSWORD INPUT NOT FOUND FOR KEYPRESS LISTENER');
    }

    const registerConfirmInput = safeGetElement('register-confirm', 'id');
    if (registerConfirmInput) {
        registerConfirmInput.addEventListener('keypress', (e) => {
            if (e.key === 'Enter') {
                handleRegister(e);
            }
        });
    } else {
        console.warn('⚠️ REGISTER CONFIRM INPUT NOT FOUND FOR KEYPRESS LISTENER');
    }
});
