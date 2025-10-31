import torch
import torch.nn as nn
import torch.optim as optim
from torch.utils.data import DataLoader, Dataset
from torchvision import transforms, models
from torch.amp import GradScaler, autocast
from tqdm import tqdm
import os
from PIL import Image
import numpy as np
import matplotlib.pyplot as plt
import seaborn as sns

# 设备配置
device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
torch.backends.cudnn.benchmark = True  # 加速卷积运算

class CustomDataset(Dataset):
    def __init__(self, root_dir, transform=None):
        self.classes = sorted(os.listdir(root_dir))
        self.class_to_idx = {cls_name: i for i, cls_name in enumerate(self.classes)}
        self.images = []
        self.transform = transform
        
        # 收集所有有效图片路径
        for class_name in self.classes:
            class_path = os.path.join(root_dir, class_name)
            for img_name in os.listdir(class_path):
                if img_name.lower().endswith(('.jpg', '.png', '.jpeg')):
                    self.images.append((os.path.join(class_path, img_name), self.class_to_idx[class_name]))
    
    def __len__(self):
        return len(self.images)
    
    def __getitem__(self, idx):
        img_path, label = self.images[idx]
        try:
            with open(img_path, 'rb') as f:
                img = Image.open(f)
                if img.mode == 'P':  # 如果是调色板模式
                    img = img.convert('RGBA')  # 转换为RGBA
                img = img.convert('RGB')  # 最终转为RGB
            if self.transform:
                img = self.transform(img)
            return img, label
        except Exception as e:
            print(f"Error loading {img_path}: {e}")
            return self.__getitem__(np.random.randint(0, len(self)))

# 数据增强配置
train_transform = transforms.Compose([
    transforms.RandomResizedCrop(224, scale=(0.8, 1.0)),
    transforms.RandomHorizontalFlip(),
    transforms.ColorJitter(brightness=0.2, contrast=0.2, saturation=0.2),
    transforms.ToTensor(),
    transforms.Normalize(mean=[0.485, 0.456, 0.406], std=[0.229, 0.224, 0.225])
])

val_transform = transforms.Compose([
    transforms.Resize(256),
    transforms.CenterCrop(224),
    transforms.ToTensor(),
    transforms.Normalize(mean=[0.485, 0.456, 0.406], std=[0.229, 0.224, 0.225])
])

# 初始化模型 (微调最后两层)
def init_model(num_classes):
    model = models.resnet50(weights=models.ResNet50_Weights.IMAGENET1K_V2)
    
    # 冻结所有层
    for param in model.parameters():
        param.requires_grad = False
        
    # 解冻最后两层
    for param in model.layer4.parameters():
        param.requires_grad = True
    for param in model.fc.parameters():
        param.requires_grad = True
    
    # 替换最后的全连接层
    model.fc = nn.Linear(model.fc.in_features, num_classes)
    return model.to(device)

# # 训练函数
# def train_model(train_dir, val_dir, epochs=15):
    # 数据加载
    train_dataset = CustomDataset(train_dir, transform=train_transform)
    val_dataset = CustomDataset(val_dir, transform=val_transform)



    # # 在train_model函数内，加载数据集后立即添加：
    # val_dataset.class_to_idx = train_dataset.class_to_idx  # 强制使用训练集的标签体系
    # val_dataset.classes = train_dataset.classes

    # # 过滤无效样本
    # original_val_size = len(val_dataset)
    # val_dataset.images = [
    #     (path, label) for path, label in val_dataset.images 
    #     if os.path.basename(os.path.dirname(path)) in train_dataset.class_to_idx
    # ]
    # # print(f"过滤后验证集样本数: {len(val_dataset)}/{original_val_size}")
    
    # 动态调整batch_size防止OOM
    max_batch_size = 64 if torch.cuda.memory_reserved() > 3.8e9 else 32
    train_loader = DataLoader(
        train_dataset,
        batch_size=max_batch_size,
        shuffle=True,
        num_workers=4,
        pin_memory=True,
        persistent_workers=True
    )
    val_loader = DataLoader(
        val_dataset,
        batch_size=max_batch_size * 2,
        num_workers=4,
        pin_memory=True
    )
    
    # 模型初始化
    model = init_model(len(train_dataset.classes))
    # print(f"模型输出层维度检查: {model.fc.out_features} (需等于训练集类别数 {len(train_dataset.classes)})")
    criterion = nn.CrossEntropyLoss()
    optimizer = optim.AdamW(
        filter(lambda p: p.requires_grad, model.parameters()),
        lr=0.0005,
        weight_decay=0.01
    )
    scheduler = optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=epochs)
    scaler = GradScaler('cuda')  # 混合精度训练
    
    # 训练循环
    best_acc = 0.0
    for epoch in range(epochs):
        model.train()
        running_loss = 0.0
        progress_bar = tqdm(train_loader, desc=f'Epoch {epoch+1}/{epochs}')
        
        for images, labels in progress_bar:
            images, labels = images.to(device, non_blocking=True), labels.to(device, non_blocking=True)
            
            # 混合精度训练
            with autocast('cuda'):
                outputs = model(images)
                loss = criterion(outputs, labels)
            
            optimizer.zero_grad(set_to_none=True)
            scaler.scale(loss).backward()
            scaler.step(optimizer)
            scaler.update()
            
            running_loss += loss.item()
            progress_bar.set_postfix({'loss': running_loss / (progress_bar.n + 1)})
        
        # 验证
        model.eval()
        correct = 0
        total = 0
        with torch.no_grad():
            for images, labels in val_loader:
                images, labels = images.to(device), labels.to(device)
                outputs = model(images)
                _, predicted = torch.max(outputs.data, 1)
                total += labels.size(0)
                correct += (predicted == labels).sum().item()
        
        val_acc = correct / total
        print(f'Val Acc: {val_acc:.4f}')
        
        # 保存最佳模型
        if val_acc > best_acc:
            best_acc = val_acc
            torch.save({
                'model_state_dict': model.state_dict(),
                'class_to_idx': train_dataset.class_to_idx
            }, 'best_model.pth')
        
        scheduler.step()
    
    print(f'Training complete. Best Val Acc: {best_acc:.4f}')


# 训练函数
def train_model(train_dir, val_dir, epochs=15):
    # 数据加载
    train_dataset = CustomDataset(train_dir, transform=train_transform)
    val_dataset = CustomDataset(val_dir, transform=val_transform)
    
    # 确保验证集使用与训练集相同的类别映射
    val_dataset.class_to_idx = train_dataset.class_to_idx
    val_dataset.classes = train_dataset.classes
    
    # 过滤验证集中不在训练集中的类别
    original_val_size = len(val_dataset)
    val_dataset.images = [
        (path, label) for path, label in val_dataset.images 
        if os.path.basename(os.path.dirname(path)) in train_dataset.class_to_idx
    ]
    print(f"过滤后验证集样本数: {len(val_dataset)}/{original_val_size}")
    
    # 数据加载器
    max_batch_size = 64 if torch.cuda.memory_reserved() > 3.8e9 else 32
    train_loader = DataLoader(
        train_dataset,
        batch_size=max_batch_size,
        shuffle=True,
        num_workers=4,
        pin_memory=True,
        persistent_workers=True
    )
    val_loader = DataLoader(
        val_dataset,
        batch_size=max_batch_size * 2,
        num_workers=4,
        pin_memory=True
    )
    
    # 模型初始化
    model = init_model(len(train_dataset.classes))
    criterion = nn.CrossEntropyLoss()
    optimizer = optim.AdamW(
        filter(lambda p: p.requires_grad, model.parameters()),
        lr=0.0005,
        weight_decay=0.01
    )
    scheduler = optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=epochs)
    scaler = GradScaler()
    
    # 记录训练过程的指标
    history = {
        'train_loss': [],
        'val_loss': [],
        'val_acc': [],
        'lr': []
    }
    
    best_acc = 0.0
    for epoch in range(epochs):
        model.train()
        running_loss = 0.0
        progress_bar = tqdm(train_loader, desc=f'Epoch {epoch+1}/{epochs}')
        
        for images, labels in progress_bar:
            images, labels = images.to(device, non_blocking=True), labels.to(device, non_blocking=True)
            
            with autocast(device_type='cuda', dtype=torch.float16):
                outputs = model(images)
                loss = criterion(outputs, labels)
            
            optimizer.zero_grad(set_to_none=True)
            scaler.scale(loss).backward()
            scaler.step(optimizer)
            scaler.update()
            
            running_loss += loss.item()
            progress_bar.set_postfix({'loss': running_loss / (progress_bar.n + 1)})
        
        # 记录训练损失
        epoch_train_loss = running_loss / len(train_loader)
        history['train_loss'].append(epoch_train_loss)
        
        # 验证
        model.eval()
        val_loss = 0.0
        correct = 0
        total = 0
        with torch.no_grad():
            for images, labels in val_loader:
                images, labels = images.to(device), labels.to(device)
                outputs = model(images)
                loss = criterion(outputs, labels)
                val_loss += loss.item()
                _, predicted = torch.max(outputs.data, 1)
                total += labels.size(0)
                correct += (predicted == labels).sum().item()
        
        val_acc = correct / total
        history['val_loss'].append(val_loss / len(val_loader))
        history['val_acc'].append(val_acc)
        history['lr'].append(optimizer.param_groups[0]['lr'])
        
        print(f'Epoch {epoch+1}: Train Loss: {epoch_train_loss:.4f}, Val Loss: {history["val_loss"][-1]:.4f}, Val Acc: {val_acc:.4f}')
        
        # 保存最佳模型
        if val_acc > best_acc:
            best_acc = val_acc
            torch.save({
                'model_state_dict': model.state_dict(),
                'class_to_idx': train_dataset.class_to_idx,
                'history': history
            }, 'best_model.pth')
        
        scheduler.step()
    
    print(f'Training complete. Best Val Acc: {best_acc:.4f}')
    
    # 可视化训练过程
    plot_training_history(history)

# 可视化函数
def plot_training_history(history):
    plt.figure(figsize=(15, 5))
    
    # 训练和验证损失
    plt.subplot(1, 3, 1)
    plt.plot(history['train_loss'], label='Train Loss')
    plt.plot(history['val_loss'], label='Val Loss')
    plt.title('Training and Validation Loss')
    plt.xlabel('Epoch')
    plt.ylabel('Loss')
    plt.legend()
    
    # 验证准确率
    plt.subplot(1, 3, 2)
    plt.plot(history['val_acc'], label='Val Accuracy')
    plt.title('Validation Accuracy')
    plt.xlabel('Epoch')
    plt.ylabel('Accuracy')
    plt.legend()
    
    # 学习率变化
    plt.subplot(1, 3, 3)
    plt.plot(history['lr'], label='Learning Rate')
    plt.title('Learning Rate Schedule')
    plt.xlabel('Epoch')
    plt.ylabel('LR')
    plt.legend()
    
    plt.tight_layout()
    plt.savefig('training_history.png')
    plt.show()



# 执行训练
if __name__ == "__main__":
    # train_dir = r"D:\Datas\课程\2025-2026学年第一学期\智能应用项目综合实训（二）\all\train"  # 替换为采样后的训练集路径
    train_dir = r"D:\train-product-model\data\all\train"  # 替换为采样后的训练集路径
    val_dir = r"D:\train-product-model\data\all\test"     # 替换为验证集路径

    # # 在main函数中添加检查
    # print("训练集前5个类别:", sorted(os.listdir(train_dir))[:5])
    # print("验证集前5个类别:", sorted(os.listdir(val_dir))[:5])
    
    train_model(train_dir, val_dir, epochs=15)