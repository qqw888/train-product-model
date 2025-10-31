from flask import Flask, request, jsonify, send_from_directory, render_template
import onnxruntime as ort
import numpy as np
from PIL import Image
import io
from torchvision import transforms
import onnx
import json
import os
import pymysql
from datetime import datetime
import base64
from decimal import Decimal
import re

app = Flask(__name__, static_url_path='/static')

# 加载ONNX模型
sess = ort.InferenceSession("product_resnet50.onnx")

# 从ONNX元数据中提取类别映射
onnx_model = onnx.load("product_resnet50.onnx")
metadata = {prop.key: prop.value for prop in onnx_model.metadata_props}

# 解析class_to_idx和idx_to_class
class_to_idx = json.loads(metadata['class_to_idx'])
idx_to_class = json.loads(metadata['idx_to_class'])

# MySQL数据库配置
DB_CONFIG = {
    'host': 'localhost',
    'user': 'root',
    'password': '200310',
    'database': 'commodity_db',
    'charset': 'utf8mb4',
    'cursorclass': pymysql.cursors.DictCursor
}

def get_db_connection():
    """获取数据库连接"""
    return pymysql.connect(**DB_CONFIG)

def init_database():
    """初始化数据库表结构"""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # 创建订单表（如果不存在）
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS orders (
            id INT AUTO_INCREMENT PRIMARY KEY,
            items JSON NOT NULL,
            total_price DECIMAL(10,2) NOT NULL,
            status ENUM('pending', 'completed', 'cancelled') DEFAULT 'pending',
            created_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
        )
    ''')
    
    conn.commit()
    conn.close()
    print("✅ 数据库表初始化完成")

def preprocess_image(image_bytes):
    """预处理图片"""
    transform = transforms.Compose([
        transforms.Resize(256),
        transforms.CenterCrop(224),
        transforms.ToTensor(),
        transforms.Normalize(
            mean=[0.485, 0.456, 0.406], 
            std=[0.229, 0.224, 0.225]
        )
    ])
    
    img = Image.open(io.BytesIO(image_bytes)).convert("RGB")
    img_tensor = transform(img)
    img_array = img_tensor.numpy()
    img_array = np.expand_dims(img_array, axis=0)
    return img_array.astype(np.float32)

def clean_product_name(product_name):
    """清理商品名称，提高数据库查询匹配率"""
    # 移除特殊字符和多余空格
    cleaned = re.sub(r'[^\w\s]', ' ', product_name)
    cleaned = re.sub(r'\s+', ' ', cleaned).strip()
    return cleaned

def find_best_match(product_name):
    """在数据库中查找最佳匹配的商品"""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    cleaned_name = clean_product_name(product_name)
    print(f"🔍 搜索商品: {product_name} -> {cleaned_name}")
    
    try:
        # 策略1: 精确匹配
        cursor.execute('''
            SELECT commodity_name, commodity_price, commodity_detail_page, 
                   category_order, image_count
            FROM commodities 
            WHERE commodity_name = %s
        ''', (cleaned_name,))
        result = cursor.fetchone()
        
        if result:
            print(f"✅ 精确匹配找到: {result['commodity_name']}")
            return result
        
        # 策略2: 模糊匹配（包含关系）
        cursor.execute('''
            SELECT commodity_name, commodity_price, commodity_detail_page, 
                   category_order, image_count
            FROM commodities 
            WHERE commodity_name LIKE %s
            ORDER BY LENGTH(commodity_name) ASC
            LIMIT 5
        ''', (f'%{cleaned_name}%',))
        results = cursor.fetchall()
        
        if results:
            # 选择名称长度最短的（通常最接近）
            best_match = min(results, key=lambda x: len(x['commodity_name']))
            print(f"✅ 模糊匹配找到: {best_match['commodity_name']}")
            return best_match
        
        # 策略3: 分词匹配（更复杂的模糊匹配）
        words = cleaned_name.split()
        if len(words) > 1:
            # 构建多个关键词的查询
            like_conditions = ['%' + word + '%' for word in words if len(word) > 1]
            if like_conditions:
                placeholders = ','.join(['%s'] * len(like_conditions))
                query = f'''
                    SELECT commodity_name, commodity_price, commodity_detail_page, 
                           category_order, image_count,
                           (LENGTH(commodity_name) - LENGTH(REPLACE(commodity_name, %s, ''))) as match_score
                    FROM commodities 
                    WHERE commodity_name LIKE %s
                    ORDER BY match_score DESC, LENGTH(commodity_name) ASC
                    LIMIT 1
                '''
                cursor.execute(query, (cleaned_name, f'%{cleaned_name}%'))
                result = cursor.fetchone()
                if result:
                    print(f"✅ 分词匹配找到: {result['commodity_name']}")
                    return result
        
        # 策略4: 搜索所有商品，计算相似度
        cursor.execute('''
            SELECT commodity_name, commodity_price, commodity_detail_page, 
                   category_order, image_count
            FROM commodities 
        ''')
        all_products = cursor.fetchall()
        
        best_match = None
        best_score = 0
        
        for product in all_products:
            db_name = product['commodity_name'].lower()
            search_name = cleaned_name.lower()
            
            # 计算相似度分数
            score = 0
            if search_name in db_name:
                score += 10  # 包含关系加分
            if db_name in search_name:
                score += 5   # 被包含关系加分
            
            # 计算共同词汇
            db_words = set(db_name.split())
            search_words = set(search_name.split())
            common_words = db_words.intersection(search_words)
            score += len(common_words) * 3
            
            if score > best_score:
                best_score = score
                best_match = product
        
        if best_match and best_score > 2:
            print(f"✅ 相似度匹配找到: {best_match['commodity_name']} (分数: {best_score})")
            return best_match
        
        print(f"❌ 未找到匹配的商品: {product_name}")
        return None
        
    except Exception as e:
        print(f"❌ 数据库查询错误: {e}")
        return None
    finally:
        conn.close()

def get_product_details(product_name):
    """根据模型识别的商品名称获取详细信息"""
    product_data = find_best_match(product_name)
    
    if product_data:
        return {
            'name': product_data['commodity_name'],
            'price': float(product_data['commodity_price']),
            'detail_page': product_data['commodity_detail_page'],
            'category_order': product_data['category_order'],
            'image_count': product_data['image_count'],
            'description': f"商品编号: {product_data['category_order']} | 库存: {product_data['image_count']}件",
            'match_type': 'exact',  # 可以扩展为显示匹配类型
            'original_name': product_name  # 保留原始识别名称
        }
    else:
        # 如果数据库中没有找到匹配的商品
        return {
            'name': product_name,
            'price': 10.0,
            'detail_page': '#',
            'category_order': 0,
            'image_count': 0,
            'description': '⚠️ 商品信息未在数据库中找到，请手动确认',
            'match_type': 'not_found',
            'original_name': product_name
        }

# 当前购物车
current_cart = []

def calculate_cart_total():
    """计算购物车总价"""
    return sum(Decimal(str(item['total_price'])) for item in current_cart)

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/api/products/search', methods=['GET'])
def search_products():
    """商品搜索API"""
    query = request.args.get('q', '')
    if not query:
        return jsonify({'products': []})
    
    conn = get_db_connection()
    cursor = conn.cursor()
    
    try:
        cursor.execute('''
            SELECT commodity_name, commodity_price, commodity_detail_page, category_order
            FROM commodities 
            WHERE commodity_name LIKE %s
            ORDER BY category_order
            LIMIT 20
        ''', (f'%{query}%',))
        
        products = cursor.fetchall()
        return jsonify({
            'products': [{
                'name': p['commodity_name'],
                'price': float(p['commodity_price']),
                'detail_page': p['commodity_detail_page'],
                'category_order': p['category_order']
            } for p in products]
        })
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500
    finally:
        conn.close()

@app.route('/api/products/all', methods=['GET'])
def get_all_products():
    """获取所有商品列表"""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    try:
        cursor.execute('''
            SELECT commodity_name, commodity_price, commodity_detail_page, category_order
            FROM commodities 
            ORDER BY category_order 
            LIMIT 100
        ''')
        products = cursor.fetchall()
        
        return jsonify({
            'products': [{
                'name': p['commodity_name'],
                'price': float(p['commodity_price']),
                'detail_page': p['commodity_detail_page'],
                'category_order': p['category_order']
            } for p in products]
        })
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500
    finally:
        conn.close()

@app.route('/predict', methods=['POST'])
def predict():
    """商品识别预测"""
    if 'image' not in request.files:
        return jsonify({'error': '没有上传图片'}), 400
    
    file = request.files['image']
    if file.filename == '':
        return jsonify({'error': '没有选择文件'}), 400
    
    try:
        # 读取图片并预处理
        image_bytes = file.read()
        input_image = preprocess_image(image_bytes)
        
        # 运行推理
        input_name = sess.get_inputs()[0].name
        output_name = sess.get_outputs()[0].name
        outputs = sess.run([output_name], {input_name: input_image})
        
        # 计算Softmax概率
        scores = np.exp(outputs[0]) / np.sum(np.exp(outputs[0]))
        predicted_idx = np.argmax(scores)
        confidence = float(scores[0][predicted_idx])
        predicted_class = idx_to_class[str(predicted_idx)]
        
        print(f"🎯 模型识别结果: {predicted_class} (置信度: {confidence:.2%})")
        
        # 根据识别结果查询数据库
        product_details = get_product_details(predicted_class)
        
        # 将图片转换为base64用于前端显示
        img_base64 = base64.b64encode(image_bytes).decode('utf-8')
        
        return jsonify({
            'predicted_class': predicted_class,
            'predicted_idx': int(predicted_idx),
            'confidence': confidence,
            'product_details': product_details,
            'image_preview': f"data:image/jpeg;base64,{img_base64}"
        })
        
    except Exception as e:
        print(f"❌ 预测错误: {e}")
        return jsonify({'error': str(e)}), 500

@app.route('/api/cart/add', methods=['POST'])
def add_to_cart():
    """添加到购物车"""
    data = request.json
    product_data = data.get('product')
    
    if not product_data:
        return jsonify({'error': '没有商品信息'}), 400
    
    # 查找购物车中是否已有该商品
    existing_item = None
    for item in current_cart:
        if item['name'] == product_data['name']:
            existing_item = item
            break
    
    if existing_item:
        existing_item['quantity'] += 1
        existing_item['total_price'] = float(Decimal(str(existing_item['price'])) * existing_item['quantity'])
        message = f"已更新 {product_data['name']} 数量"
    else:
        cart_item = {
            'name': product_data['name'],
            'price': product_data['price'],
            'quantity': 1,
            'total_price': product_data['price'],
            'description': product_data.get('description', ''),
            'detail_page': product_data.get('detail_page', '#'),
            'match_type': product_data.get('match_type', 'unknown')
        }
        current_cart.append(cart_item)
        message = f"已添加 {product_data['name']} 到购物车"
    
    return jsonify({
        'success': True,
        'cart_count': len(current_cart),
        'cart_total': float(calculate_cart_total()),
        'message': message
    })

@app.route('/api/cart', methods=['GET'])
def get_cart():
    """获取购物车"""
    return jsonify({
        'items': current_cart,
        'total': float(calculate_cart_total()),
        'count': len(current_cart)
    })

@app.route('/api/cart/update', methods=['POST'])
def update_cart():
    """更新购物车商品"""
    data = request.json
    item_index = data.get('index')
    action = data.get('action')
    
    if item_index is None or item_index >= len(current_cart):
        return jsonify({'error': '无效的商品索引'}), 400
    
    item_name = current_cart[item_index]['name']
    
    if action == 'increase':
        current_cart[item_index]['quantity'] += 1
        message = f"已增加 {item_name} 数量"
    elif action == 'decrease':
        current_cart[item_index]['quantity'] -= 1
        if current_cart[item_index]['quantity'] <= 0:
            action = 'remove'
        else:
            message = f"已减少 {item_name} 数量"
    
    if action == 'remove' or current_cart[item_index]['quantity'] <= 0:
        removed_item = current_cart.pop(item_index)
        message = f"已移除 {removed_item['name']}"
    
    # 重新计算总价
    for item in current_cart:
        item['total_price'] = float(Decimal(str(item['price'])) * item['quantity'])
    
    return jsonify({
        'success': True,
        'items': current_cart,
        'total': float(calculate_cart_total()),
        'count': len(current_cart),
        'message': message
    })

@app.route('/api/cart/clear', methods=['POST'])
def clear_cart():
    """清空购物车"""
    global current_cart
    current_cart = []
    return jsonify({'success': True, 'message': '购物车已清空'})

@app.route('/api/orders', methods=['POST'])
def create_order():
    """创建订单"""
    if not current_cart:
        return jsonify({'error': '购物车为空'}), 400
    
    total_price = calculate_cart_total()
    
    conn = get_db_connection()
    cursor = conn.cursor()
    
    try:
        items_json = json.dumps(current_cart, default=str)
        
        cursor.execute('''
            INSERT INTO orders (items, total_price, status)
            VALUES (%s, %s, 'pending')
        ''', (items_json, float(total_price)))
        
        order_id = cursor.lastrowid
        conn.commit()
        
        return jsonify({
            'success': True,
            'order_id': order_id,
            'total_price': float(total_price),
            'items_count': len(current_cart),
            'message': f'订单 #{order_id} 创建成功'
        })
        
    except Exception as e:
        conn.rollback()
        return jsonify({'error': f'创建订单失败: {str(e)}'}), 500
    finally:
        conn.close()

@app.route('/api/orders/<int:order_id>/cancel', methods=['POST'])
def cancel_order(order_id):
    """取消订单"""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    try:
        cursor.execute('UPDATE orders SET status = "cancelled" WHERE id = %s', (order_id,))
        conn.commit()
        
        global current_cart
        current_cart = []
        
        return jsonify({
            'success': True,
            'message': f'订单 #{order_id} 已取消'
        })
        
    except Exception as e:
        conn.rollback()
        return jsonify({'error': f'取消订单失败: {str(e)}'}), 500
    finally:
        conn.close()

@app.route('/api/orders/<int:order_id>/complete', methods=['POST'])
def complete_order(order_id):
    """完成订单"""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    try:
        cursor.execute('UPDATE orders SET status = "completed" WHERE id = %s', (order_id,))
        conn.commit()
        
        # 获取订单详情
        cursor.execute('SELECT * FROM orders WHERE id = %s', (order_id,))
        order = cursor.fetchone()
        
        global current_cart
        order_summary = {
            'order_id': order_id,
            'items': current_cart.copy(),
            'total_price': float(calculate_cart_total()),
            'completion_time': datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        }
        
        current_cart = []
        
        return jsonify({
            'success': True,
            'order_summary': order_summary,
            'message': f'订单 #{order_id} 已完成'
        })
        
    except Exception as e:
        conn.rollback()
        return jsonify({'error': f'完成订单失败: {str(e)}'}), 500
    finally:
        conn.close()

@app.route('/api/orders', methods=['GET'])
def get_orders():
    """获取订单历史"""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    try:
        cursor.execute('''
            SELECT id, items, total_price, status, created_time 
            FROM orders 
            ORDER BY created_time DESC 
            LIMIT 10
        ''')
        orders = cursor.fetchall()
        
        order_list = []
        for order in orders:
            order_list.append({
                'id': order['id'],
                'items': json.loads(order['items']),
                'total_price': float(order['total_price']),
                'status': order['status'],
                'created_time': order['created_time'].strftime('%Y-%m-%d %H:%M:%S')
            })
        
        return jsonify({'orders': order_list})
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500
    finally:
        conn.close()

# 静态文件服务
@app.route('/static/<path:path>')
def send_static(path):
    return send_from_directory('static', path)

if __name__ == '__main__':
    init_database()
    app.run(host='0.0.0.0', port=5000, debug=True)