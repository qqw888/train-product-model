$(document).ready(function() {
    // 初始化页面
    loadPopularProducts();
    
    // 显示购物车侧边栏
    $('#showCartBtn').click(function() {
        var cartSidebar = new bootstrap.Offcanvas(document.getElementById('cartSidebar'));
        cartSidebar.show();
        updateCartDisplay();
    });
    
    // 显示订单历史弹窗
    $('#showOrdersBtn').click(function() {
        loadOrderHistory();
        var ordersModal = new bootstrap.Modal(document.getElementById('ordersModal'));
        ordersModal.show();
    });
    
    // 商品搜索功能
    $('#searchBtn').click(searchProducts);
    $('#searchInput').keypress(function(e) {
        if (e.which === 13) {
            searchProducts();
        }
    });
});

function loadPopularProducts() {
    $.get('/api/products/all', function(data) {
        if (data.products && data.products.length > 0) {
            let html = '';
            data.products.slice(0, 8).forEach(product => {
                html += `
                    <div class="col">
                        <div class="card h-100">
                            <div class="card-body">
                                <h6 class="card-title">${product.name}</h6>
                                <p class="card-text text-success">¥${product.price.toFixed(2)}</p>
                            </div>
                            <div class="card-footer bg-transparent">
                                <button class="btn btn-sm btn-outline-primary add-to-cart-btn" 
                                    data-name="${product.name}" 
                                    data-price="${product.price}"
                                    data-detail="${product.detail_page}">
                                    加入购物车
                                </button>
                            </div>
                        </div>
                    </div>
                `;
            });
            $('#popularProducts').html(html);
            
            // 绑定加入购物车按钮事件
            $('.add-to-cart-btn').click(function() {
                const product = {
                    name: $(this).data('name'),
                    price: $(this).data('price'),
                    detail_page: $(this).data('detail')
                };
                addToCart(product);
            });
        }
    }).fail(function() {
        $('#popularProducts').html('<div class="col-12 text-center text-muted">加载商品失败，请刷新重试</div>');
    });
}

function searchProducts() {
    const query = $('#searchInput').val().trim();
    if (!query) return;
    
    $.get('/api/products/search', { q: query }, function(data) {
        if (data.products && data.products.length > 0) {
            let html = '';
            data.products.forEach(product => {
                html += `
                    <div class="col">
                        <div class="card h-100">
                            <div class="card-body">
                                <h6 class="card-title">${product.name}</h6>
                                <p class="card-text text-success">¥${product.price.toFixed(2)}</p>
                            </div>
                            <div class="card-footer bg-transparent">
                                <button class="btn btn-sm btn-outline-primary add-to-cart-btn" 
                                    data-name="${product.name}" 
                                    data-price="${product.price}"
                                    data-detail="${product.detail_page}">
                                    加入购物车
                                </button>
                            </div>
                        </div>
                    </div>
                `;
            });
            $('#searchResults').html(html);
            
            // 绑定加入购物车按钮事件
            $('.add-to-cart-btn').click(function() {
                const product = {
                    name: $(this).data('name'),
                    price: $(this).data('price'),
                    detail_page: $(this).data('detail')
                };
                addToCart(product);
            });
        } else {
            $('#searchResults').html('<div class="col-12 text-center text-muted">没有找到相关商品</div>');
        }
    }).fail(function() {
        $('#searchResults').html('<div class="col-12 text-center text-danger">搜索失败，请重试</div>');
    });
}

function loadOrderHistory() {
    $.get('/api/orders', function(data) {
        if (data.orders && data.orders.length > 0) {
            let html = '';
            data.orders.forEach(order => {
                const statusClass = order.status === 'completed' ? 'text-success' : 
                                   order.status === 'cancelled' ? 'text-danger' : 'text-warning';
                const statusText = order.status === 'completed' ? '已完成' : 
                                  order.status === 'cancelled' ? '已取消' : '待处理';
                
                let actionBtn = '';
                if (order.status === 'pending') {
                    actionBtn = `
                        <button class="btn btn-sm btn-success complete-order-btn" data-id="${order.id}">完成</button>
                        <button class="btn btn-sm btn-danger cancel-order-btn" data-id="${order.id}">取消</button>
                    `;
                }
                
                html += `
                    <tr>
                        <td>#${order.id}</td>
                        <td>${order.items.length}</td>
                        <td>¥${order.total_price.toFixed(2)}</td>
                        <td><span class="${statusClass}">${statusText}</span></td>
                        <td>${order.created_time}</td>
                        <td>
                            ${actionBtn}
                            <button class="btn btn-sm btn-outline-primary view-order-btn" data-id="${order.id}">详情</button>
                        </td>
                    </tr>
                `;
            });
            $('#ordersTableBody').html(html);
            
            // 绑定订单操作按钮事件
            $('.complete-order-btn').click(function() {
                const orderId = $(this).data('id');
                completeOrder(orderId);
            });
            
            $('.cancel-order-btn').click(function() {
                const orderId = $(this).data('id');
                cancelOrder(orderId);
            });
            
            $('.view-order-btn').click(function() {
                const orderId = $(this).data('id');
                viewOrderDetails(orderId);
            });
        }
    }).fail(function() {
        $('#ordersTableBody').html('<tr><td colspan="6" class="text-center text-danger">加载订单失败</td></tr>');
    });
}

function completeOrder(orderId) {
    $.post(`/api/orders/${orderId}/complete`, function(response) {
        if (response.success) {
            alert(response.message);
            loadOrderHistory();
        }
    }).fail(function() {
        alert('完成订单失败');
    });
}

function cancelOrder(orderId) {
    if (!confirm('确定要取消此订单吗？')) return;
    
    $.post(`/api/orders/${orderId}/cancel`, function(response) {
        if (response.success) {
            alert(response.message);
            loadOrderHistory();
        }
    }).fail(function() {
        alert('取消订单失败');
    });
}

function viewOrderDetails(orderId) {
    // 这里可以扩展显示订单详情的逻辑
    alert(`查看订单 #${orderId} 的详情`);
}