# mysql_commodity_importer.py
import os
import pymysql
from tqdm import tqdm

def main():
    """主函数：将商品数据导入MySQL数据库"""
    
    # ==================== 配置区域 ====================
    # 数据库配置（请根据您的实际情况修改）
    DB_CONFIG = {
        'host': 'localhost',      # MySQL主机地址
        'user': 'root',           # MySQL用户名
        'password': '200310',     # MySQL密码
        'database': 'commodity_db', # 数据库名称
        'charset': 'utf8mb4',
        'port': 3306             # MySQL端口
    }
    
    # 数据集路径（请根据您的实际情况修改）
    DATASET_PATH = r'D:\train-product-model\data\all\train'  # 训练集路径
    
    # 批量插入大小
    BATCH_SIZE = 100
    
    # ==================== 执行代码 ====================
    print("🏪 商品数据导入MySQL系统")
    print("=" * 60)
    
    # 连接数据库
    try:
        connection = pymysql.connect(
            host=DB_CONFIG['host'],
            user=DB_CONFIG['user'],
            password=DB_CONFIG['password'],
            database=DB_CONFIG['database'],
            charset=DB_CONFIG['charset'],
            cursorclass=pymysql.cursors.DictCursor
        )
        cursor = connection.cursor()
        print("✅ 数据库连接成功！")
    except Exception as e:
        print(f"❌ 数据库连接失败: {e}")
        return
    
    try:
        # 步骤1: 检查数据集目录
        print(f"\n🔍 步骤1: 扫描数据集目录 {DATASET_PATH}")
        
        if not os.path.exists(DATASET_PATH):
            print(f"❌ 数据集路径不存在: {DATASET_PATH}")
            return
        
        # 获取所有类别目录
        all_items = os.listdir(DATASET_PATH)
        category_dirs = []
        for item in all_items:
            item_path = os.path.join(DATASET_PATH, item)
            if os.path.isdir(item_path):
                category_dirs.append(item)
        
        if not category_dirs:
            print("❌ 没有找到任何商品类别目录")
            return
        
        print(f"📁 找到 {len(category_dirs)} 个商品类别目录")
        
        # 步骤2: 扫描每个类别的详细信息
        print("\n📊 步骤2: 扫描类别详细信息")
        categories_info = []
        
        for category_name in tqdm(category_dirs, desc="扫描类别"):
            category_path = os.path.join(DATASET_PATH, category_name)
            
            # 统计图片数量
            image_count = 0
            try:
                for file in os.listdir(category_path):
                    if file.lower().endswith(('.jpg', '.jpeg', '.png', '.bmp', '.webp')):
                        image_count += 1
            except Exception as e:
                print(f"⚠️ 扫描类别 {category_name} 失败: {e}")
                continue
            
            categories_info.append({
                'name': category_name,
                'image_count': image_count
            })
        
        # 按名称排序
        categories_info.sort(key=lambda x: x['name'])
        
        total_images = sum(cat['image_count'] for cat in categories_info)
        print(f"✅ 扫描完成: {len(categories_info)} 个类别, {total_images} 张图片")
        
        # 步骤3: 生成商品数据
        print("\n📝 步骤3: 生成商品数据")
        commodity_data = []
        
        for index, cat_info in enumerate(categories_info, 1):
            commodity_data.append({
                'commodity_name': cat_info['name'],
                'commodity_detail_page': cat_info['name'],  # 详情页=商品名称
                'commodity_price': float(index),           # 价格=类别顺序
                'category_order': index,
                'image_count': cat_info['image_count']
            })
        
        # 显示前5个示例
        print("\n📋 商品数据示例（前5个）:")
        for i in range(min(5, len(commodity_data))):
            item = commodity_data[i]
            print(f"  {i+1}. {item['commodity_name']}")
            print(f"     价格: {item['commodity_price']}元, 顺序: {item['category_order']}, 图片数: {item['image_count']}")
        
        # 步骤4: 创建数据表（如果不存在）
        print("\n🗄️ 步骤4: 准备数据表")
        create_table_sql = """
        CREATE TABLE IF NOT EXISTS commodities (
            id INT AUTO_INCREMENT PRIMARY KEY,
            commodity_name VARCHAR(500) NOT NULL COMMENT '商品名称',
            commodity_detail_page VARCHAR(1000) COMMENT '商品详情页',
            commodity_price DECIMAL(10,2) NOT NULL COMMENT '商品价格',
            category_order INT NOT NULL COMMENT '类别顺序',
            image_count INT DEFAULT 0 COMMENT '图片数量',
            created_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
            UNIQUE KEY idx_commodity_name (commodity_name(255)),
            KEY idx_category_order (category_order),
            KEY idx_commodity_price (commodity_price)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='商品信息表'
        """
        
        cursor.execute(create_table_sql)
        connection.commit()
        print("✅ 数据表准备就绪")
        
        # 步骤5: 插入数据到MySQL
        print(f"\n📥 步骤5: 插入数据到MySQL（批量大小: {BATCH_SIZE}）")
        
        insert_sql = """
        INSERT INTO commodities 
        (commodity_name, commodity_detail_page, commodity_price, category_order, image_count) 
        VALUES (%(commodity_name)s, %(commodity_detail_page)s, %(commodity_price)s, %(category_order)s, %(image_count)s)
        ON DUPLICATE KEY UPDATE 
            commodity_detail_page = VALUES(commodity_detail_page),
            commodity_price = VALUES(commodity_price),
            category_order = VALUES(category_order),
            image_count = VALUES(image_count),
            updated_time = CURRENT_TIMESTAMP
        """
        
        total_count = len(commodity_data)
        success_count = 0
        error_count = 0
        
        # 分批插入
        for i in tqdm(range(0, total_count, BATCH_SIZE), desc="插入数据"):
            batch_data = commodity_data[i:i + BATCH_SIZE]
            
            try:
                cursor.executemany(insert_sql, batch_data)
                connection.commit()
                success_count += len(batch_data)
            except Exception as e:
                print(f"⚠️ 批次插入失败: {e}")
                # 尝试单条插入
                for item in batch_data:
                    try:
                        cursor.execute(insert_sql, item)
                        connection.commit()
                        success_count += 1
                    except Exception as single_e:
                        error_count += 1
                        print(f"   ❌ 插入失败: {item['commodity_name'][:30]}... - {single_e}")
        
        print(f"✅ 数据插入完成: 成功 {success_count}, 失败 {error_count}, 总计 {total_count}")
        
        # 步骤6: 验证数据
        print("\n🔍 步骤6: 验证数据库数据")
        
        # 统计信息
        cursor.execute("SELECT COUNT(*) as total_count FROM commodities")
        total_in_db = cursor.fetchone()['total_count']
        
        cursor.execute("SELECT SUM(image_count) as total_images FROM commodities")
        total_images_in_db = cursor.fetchone()['total_images'] or 0
        
        cursor.execute("SELECT MIN(commodity_price) as min_price, MAX(commodity_price) as max_price FROM commodities")
        price_range = cursor.fetchone()
        
        print(f"📊 数据库验证结果:")
        print(f"✅ 商品类别数: {total_in_db}")
        print(f"✅ 总图片数量: {total_images_in_db}")
        print(f"✅ 价格范围: {price_range['min_price']} - {price_range['max_price']} 元")
        
        # 显示前10个商品
        cursor.execute("""
            SELECT category_order, commodity_name, commodity_price, image_count 
            FROM commodities 
            ORDER BY category_order 
            LIMIT 10
        """)
        examples = cursor.fetchall()
        
        print(f"\n📋 数据库中的商品示例（前10个）:")
        for example in examples:
            name_display = example['commodity_name'][:35] + "..." if len(example['commodity_name']) > 35 else example['commodity_name']
            print(f"   {example['category_order']:4d}. {name_display:38} "
                  f"- {example['commodity_price']:5.1f}元 ({example['image_count']:4d}图)")
        
        print("\n🎉 数据导入完成！")
        print("💡 您可以在MySQL中执行以下查询来查看数据:")
        print("   SELECT * FROM commodities LIMIT 10;")
        print("   SELECT COUNT(*) as total_categories FROM commodities;")
        
    except Exception as e:
        print(f"❌ 执行过程中发生错误: {e}")
        connection.rollback()
    
    finally:
        # 关闭数据库连接
        cursor.close()
        connection.close()
        print("\n🔌 数据库连接已关闭")

if __name__ == "__main__":
    main()