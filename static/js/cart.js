// 购物车相关功能
function addToCart(product) {
    // 显示加载状态
    const btn = $(`button[data-name="${product.name}"]`);
    btn.prop('disabled', true).html('<span class="spinner-border spinner-border-sm" role="status" aria-hidden="true"></span> 添加中...');
    
    $.ajax({
        url: '/api/cart/add',
        type: 'POST',
        contentType: 'application/json',
        data: JSON.stringify({ product: product }),
        success: function(response) {
            if (response.success) {
                showToast(response.message);
                updateCartDisplay();
            } else {
                showToast('添加失败: ' + (response.message || '未知错误'), 'danger');
            }
        },
        error: function(xhr) {
            const error = xhr.responseJSON ? xhr.responseJSON.error : '添加到购物车失败';
            showToast(error, 'danger');
        },
        complete: function() {
            btn.prop('disabled', false).text('加入购物车');
        }
    });
}

function updateCartDisplay() {
    $.ajax({
        url: '/api/cart',
        type: 'GET',
        success: function(data) {
            $('#cartCount').text(data.count);
            
            if (data.items && data.items.length > 0) {
                let html = '';
                data.items.forEach((item, index) => {
                    html += `
                        <div class="cart-item mb-3 pb-3 border-bottom">
                            <div class="d-flex justify-content-between">
                                <h6 class="mb-1">${item.name}</h6>
                                <button class="btn btn-sm btn-outline-danger remove-item-btn" data-index="${index}">
                                    <i class="bi bi-trash"></i>
                                </button>
                            </div>
                            <p class="small text-muted mb-1">${item.description}</p>
                            <div class="d-flex justify-content-between align-items-center">
                                <div class="input-group input-group-sm" style="width: 120px;">
                                    <button class="btn btn-outline-secondary decrease-btn" data-index="${index}">-</button>
                                    <input type="text" class="form-control text-center quantity-input" value="${item.quantity}" readonly>
                                    <button class="btn btn-outline-secondary increase-btn" data-index="${index}">+</button>
                                </div>
                                <span class="text-success">¥${item.total_price.toFixed(2)}</span>
                            </div>
                        </div>
                    `;
                });
                $('#cartItems').html(html);
                
                // 绑定购物车操作按钮事件
                bindCartItemEvents();
            } else {
                $('#cartItems').html(`
                    <div class="text-center text-muted py-5">
                        <i class="bi bi-cart-x" style="font-size: 3rem;"></i>
                        <p>购物车是空的</p>
                    </div>
                `);
            }
            
            $('#cartTotalItems').text(data.count);
            $('#cartTotalPrice').text(`¥${data.total.toFixed(2)}`);
        },
        error: function() {
            showToast('加载购物车失败', 'danger');
        }
    });
}

function bindCartItemEvents() {
    $('.increase-btn').off('click').on('click', function() {
        updateCartItem($(this).data('index'), 'increase');
    });
    
    $('.decrease-btn').off('click').on('click', function() {
        updateCartItem($(this).data('index'), 'decrease');
    });
    
    $('.remove-item-btn').off('click').on('click', function() {
        updateCartItem($(this).data('index'), 'remove');
    });
}

function updateCartItem(index, action) {
    $.post('/api/cart/update', { index: index, action: action }, function(response) {
        if (response.success) {
            showToast(response.message);
            updateCartDisplay();
        }
    }).fail(function() {
        showToast('更新购物车失败', 'danger');
    });
}

$(document).ready(function() {
    // 清空购物车
    $('#clearCartBtn').click(function() {
        if (!confirm('确定要清空购物车吗？')) return;
        
        $.post('/api/cart/clear', function(response) {
            if (response.success) {
                showToast(response.message);
                updateCartDisplay();
            }
        }).fail(function() {
            showToast('清空购物车失败', 'danger');
        });
    });
    
    // 结算按钮
    $('#checkoutBtn').click(function() {
        $.post('/api/orders', function(response) {
            if (response.success) {
                showToast(response.message, 'success');
                updateCartDisplay();
                
                // 显示订单确认信息
                const orderSummary = `
                    <div class="alert alert-success">
                        <h5>订单 #${response.order_id} 创建成功</h5>
                        <p>商品总数: ${response.items_count}</p>
                        <p>总金额: ¥${response.total_price.toFixed(2)}</p>
                    </div>
                `;
                $('#cartItems').html(orderSummary);
            }
        }).fail(function(xhr) {
            const error = xhr.responseJSON ? xhr.responseJSON.error : '结算失败';
            showToast(error, 'danger');
        });
    });
});

function showToast(message, type = 'success') {
    const toast = $(`
        <div class="toast align-items-center text-white bg-${type} border-0 position-fixed bottom-0 end-0 m-3" role="alert" aria-live="assertive" aria-atomic="true">
            <div class="d-flex">
                <div class="toast-body">
                    ${message}
                </div>
                <button type="button" class="btn-close btn-close-white me-2 m-auto" data-bs-dismiss="toast" aria-label="Close"></button>
            </div>
        </div>
    `);
    
    $('body').append(toast);
    const toastInstance = new bootstrap.Toast(toast[0]);
    toastInstance.show();
    
    toast.on('hidden.bs.toast', function() {
        toast.remove();
    });
}