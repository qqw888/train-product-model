$(document).ready(function() {
    // 商品图片上传和识别
    $('#uploadBtn').click(uploadAndRecognize);
    
    // 图片预览
    $('#productImage').change(function() {
        const file = this.files[0];
        if (file) {
            const reader = new FileReader();
            reader.onload = function(e) {
                $('#imagePreview').attr('src', e.target.result);
                $('#imagePreviewContainer').show();
            };
            reader.readAsDataURL(file);
        }
    });
});

function uploadAndRecognize() {
    const fileInput = $('#productImage')[0];
    if (!fileInput.files || fileInput.files.length === 0) {
        alert('请先选择商品图片');
        return;
    }
    
    const formData = new FormData();
    formData.append('image', fileInput.files[0]);
    
    $('#uploadBtn').prop('disabled', true).html('<span class="spinner-border spinner-border-sm" role="status" aria-hidden="true"></span> 识别中...');
    
    $.ajax({
        url: '/predict',
        type: 'POST',
        data: formData,
        processData: false,
        contentType: false,
        success: function(response) {
            displayRecognitionResult(response);
        },
        error: function(xhr) {
            const error = xhr.responseJSON ? xhr.responseJSON.error : '识别失败，请重试';
            $('#predictionResult').html(`
                <div class="alert alert-danger">
                    <i class="bi bi-exclamation-triangle"></i> ${error}
                </div>
            `);
        },
        complete: function() {
            $('#uploadBtn').prop('disabled', false).text('识别商品');
        }
    });
}

function displayRecognitionResult(response) {
    const product = response.product_details;
    const confidence = (response.confidence * 100).toFixed(1);
    
    let matchBadge = '';
    if (product.match_type === 'exact') {
        matchBadge = '<span class="badge bg-success">精确匹配</span>';
    } else if (product.match_type === 'not_found') {
        matchBadge = '<span class="badge bg-danger">未找到</span>';
    } else {
        matchBadge = '<span class="badge bg-warning text-dark">模糊匹配</span>';
    }
    
    let html = `
        <div class="row">
            <div class="col-md-4">
                <img src="${response.image_preview}" class="img-fluid rounded mb-3" alt="识别商品">
            </div>
            <div class="col-md-8">
                <h5>${product.name}</h5>
                ${matchBadge}
                <p class="text-muted">置信度: ${confidence}%</p>
                <p>${product.description}</p>
                <p class="text-success h4">¥${product.price.toFixed(2)}</p>
                <button class="btn btn-primary add-to-cart-btn" 
                    data-name="${product.name}" 
                    data-price="${product.price}"
                    data-detail="${product.detail_page}"
                    data-description="${product.description}"
                    data-match-type="${product.match_type}">
                    加入购物车
                </button>
                <a href="${product.detail_page}" class="btn btn-outline-secondary ms-2" target="_blank">
                    查看详情
                </a>
            </div>
        </div>
    `;
    
    $('#predictionResult').html(html);
    
    // 确保绑定事件到新生成的按钮
    $('#predictionResult .add-to-cart-btn').off('click').on('click', function() {
        const product = {
            name: $(this).data('name'),
            price: $(this).data('price'),
            detail_page: $(this).data('detail'),
            description: $(this).data('description'),
            match_type: $(this).data('matchType')
        };
        addToCart(product);
    });
}