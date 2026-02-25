import sqlite3
import json
import os
from datetime import datetime
from config import Config
import logging

class HistoryManager:
    def __init__(self, db_path=None):
        self.db_path = db_path or Config.DATABASE_PATH
        self.init_database()
    
    def init_database(self):
        """初始化数据库表结构"""
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            # 创建面试记录表
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS interview_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT NOT NULL,
                    question TEXT NOT NULL,
                    answer TEXT,
                    answer_type TEXT,
                    evaluation TEXT,
                    timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
                    resume_data TEXT,
                    overall_score REAL,
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
                )
            ''')
            
            # 创建会话表
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS interview_sessions (
                    session_id TEXT PRIMARY KEY,
                    candidate_name TEXT,
                    target_position TEXT,
                    resume_summary TEXT,
                    total_questions INTEGER DEFAULT 0,
                    avg_score REAL DEFAULT 0,
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                    completed_at DATETIME
                )
            ''')
            
            # 创建统计数据表
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS statistics (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    stat_date DATE,
                    total_sessions INTEGER DEFAULT 0,
                    total_questions INTEGER DEFAULT 0,
                    avg_overall_score REAL DEFAULT 0,
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
                )
            ''')
            
            conn.commit()
            conn.close()
            logging.info("数据库初始化完成")
            
        except Exception as e:
            logging.error(f"数据库初始化失败: {str(e)}")
            raise
    
    def create_session(self, candidate_name="", target_position="", resume_summary=""):
        """创建新的面试会话"""
        import uuid
        session_id = str(uuid.uuid4())
        
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            cursor.execute('''
                INSERT INTO interview_sessions 
                (session_id, candidate_name, target_position, resume_summary)
                VALUES (?, ?, ?, ?)
            ''', (session_id, candidate_name, target_position, resume_summary))
            
            conn.commit()
            conn.close()
            
            logging.info(f"创建新会话: {session_id}")
            return session_id
            
        except Exception as e:
            logging.error(f"创建会话失败: {str(e)}")
            raise
    
    def save_interview_record(self, session_id, question, answer_data, evaluation_data, resume_data=None):
        """保存单次面试记录"""
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            # 准备数据
            answer_content = answer_data.get('content', '') if answer_data else ''
            answer_type = answer_data.get('answer_type', 'text') if answer_data else 'text'
            overall_score = evaluation_data.get('overall_score', 0) if evaluation_data else 0
            
            # 将复杂数据转换为JSON存储
            evaluation_json = json.dumps(evaluation_data, ensure_ascii=False) if evaluation_data else '{}'
            resume_json = json.dumps(resume_data, ensure_ascii=False) if resume_data else '{}'
            
            # 插入记录
            cursor.execute('''
                INSERT INTO interview_history 
                (session_id, question, answer, answer_type, evaluation, resume_data, overall_score)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            ''', (session_id, question, answer_content, answer_type, evaluation_json, resume_json, overall_score))
            
            # 更新会话统计
            self._update_session_stats(session_id)
            
            conn.commit()
            conn.close()
            
            logging.info(f"保存面试记录到会话 {session_id}")
            return True
            
        except Exception as e:
            logging.error(f"保存面试记录失败: {str(e)}")
            return False
    
    def _update_session_stats(self, session_id):
        """更新会话统计数据"""
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            # 计算会话统计数据
            cursor.execute('''
                SELECT COUNT(*), AVG(overall_score) 
                FROM interview_history 
                WHERE session_id = ?
            ''', (session_id,))
            
            count, avg_score = cursor.fetchone()
            avg_score = avg_score or 0
            
            # 更新会话表
            cursor.execute('''
                UPDATE interview_sessions 
                SET total_questions = ?, avg_score = ?
                WHERE session_id = ?
            ''', (count, round(avg_score, 2), session_id))
            
            conn.commit()
            conn.close()
            
        except Exception as e:
            logging.error(f"更新会话统计失败: {str(e)}")
    
    def get_session_history(self, session_id):
        """获取指定会话的所有记录"""
        try:
            conn = sqlite3.connect(self.db_path)
            conn.row_factory = sqlite3.Row  # 使结果可以通过列名访问
            cursor = conn.cursor()
            
            cursor.execute('''
                SELECT * FROM interview_history 
                WHERE session_id = ? 
                ORDER BY timestamp ASC
            ''', (session_id,))
            
            records = cursor.fetchall()
            conn.close()
            
            # 转换为字典格式
            history_records = []
            for record in records:
                history_records.append({
                    'id': record['id'],
                    'question': record['question'],
                    'answer': record['answer'],
                    'answer_type': record['answer_type'],
                    'evaluation': json.loads(record['evaluation']) if record['evaluation'] else {},
                    'timestamp': record['timestamp'],
                    'overall_score': record['overall_score']
                })
            
            return history_records
            
        except Exception as e:
            logging.error(f"获取会话历史失败: {str(e)}")
            return []
    
    def get_session_info(self, session_id):
        """获取会话基本信息"""
        try:
            conn = sqlite3.connect(self.db_path)
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            
            cursor.execute('SELECT * FROM interview_sessions WHERE session_id = ?', (session_id,))
            session_info = cursor.fetchone()
            conn.close()
            
            if session_info:
                return dict(session_info)
            return None
            
        except Exception as e:
            logging.error(f"获取会话信息失败: {str(e)}")
            return None
    
    def get_all_sessions(self, limit=50):
        """获取所有会话列表"""
        try:
            conn = sqlite3.connect(self.db_path)
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            
            cursor.execute('''
                SELECT * FROM interview_sessions 
                ORDER BY created_at DESC 
                LIMIT ?
            ''', (limit,))
            
            sessions = cursor.fetchall()
            conn.close()
            
            return [dict(session) for session in sessions]
            
        except Exception as e:
            logging.error(f"获取会话列表失败: {str(e)}")
            return []
    
    def delete_session(self, session_id):
        """删除指定会话及其所有记录"""
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            # 删除面试记录
            cursor.execute('DELETE FROM interview_history WHERE session_id = ?', (session_id,))
            
            # 删除会话
            cursor.execute('DELETE FROM interview_sessions WHERE session_id = ?', (session_id,))
            
            conn.commit()
            conn.close()
            
            logging.info(f"删除会话: {session_id}")
            return True
            
        except Exception as e:
            logging.error(f"删除会话失败: {str(e)}")
            return False
    
    def export_session_data(self, session_id, format_type='json'):
        """导出会话数据"""
        session_info = self.get_session_info(session_id)
        history_records = self.get_session_history(session_id)
        
        export_data = {
            'session_info': session_info,
            'interview_records': history_records,
            'export_timestamp': datetime.now().isoformat()
        }
        
        if format_type == 'json':
            return json.dumps(export_data, ensure_ascii=False, indent=2)
        else:
            # 可以添加其他格式支持（如CSV、PDF等）
            return json.dumps(export_data, ensure_ascii=False, indent=2)
    
    def get_statistics(self, days=30):
        """获取统计信息"""
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            # 获取近期统计数据
            cursor.execute('''
                SELECT 
                    DATE(created_at) as date,
                    COUNT(DISTINCT session_id) as sessions,
                    COUNT(*) as questions,
                    AVG(overall_score) as avg_score
                FROM interview_history 
                WHERE created_at >= date('now', '-{} days')
                GROUP BY DATE(created_at)
                ORDER BY date DESC
            '''.format(days))
            
            stats = cursor.fetchall()
            conn.close()
            
            return [{
                'date': row[0],
                'sessions': row[1],
                'questions': row[2],
                'avg_score': round(row[3] or 0, 2)
            } for row in stats]
            
        except Exception as e:
            logging.error(f"获取统计信息失败: {str(e)}")
            return []

# 测试代码
if __name__ == "__main__":
    # 初始化历史管理器
    history_manager = HistoryManager()
    
    print("=== 历史记录模块测试 ===")
    
    # 创建测试会话
    session_id = history_manager.create_session(
        candidate_name="张三",
        target_position="高级软件工程师",
        resume_summary="有3年前端开发经验"
    )
    print(f"创建会话ID: {session_id}")
    
    # 保存测试记录
    test_record = {
        'question': "请介绍一下你的项目经验",
        'answer_data': {
            'content': "我在ABC公司负责了一个电商网站的开发...",
            'answer_type': 'text',
            'word_count': 50
        },
        'evaluation_data': {
            'overall_score': 8.5,
            'strengths': ['回答详细', '有具体事例'],
            'weaknesses': ['技术深度不够']
        }
    }
    
    success = history_manager.save_interview_record(
        session_id,
        test_record['question'],
        test_record['answer_data'],
        test_record['evaluation_data']
    )
    print(f"保存记录: {'成功' if success else '失败'}")
    
    # 查询会话历史
    history = history_manager.get_session_history(session_id)
    print(f"\n会话记录数量: {len(history)}")
    
    for i, record in enumerate(history, 1):
        print(f"{i}. 问题: {record['question']}")
        print(f"   分数: {record['overall_score']}")
        print(f"   时间: {record['timestamp']}")
    
    # 获取会话信息
    session_info = history_manager.get_session_info(session_id)
    if session_info:
        print(f"\n会话信息:")
        print(f"  候选人: {session_info['candidate_name']}")
        print(f"  职位: {session_info['target_position']}")
        print(f"  总题数: {session_info['total_questions']}")
        print(f"  平均分: {session_info['avg_score']}")
    
    # 导出数据
    export_data = history_manager.export_session_data(session_id)
    print(f"\n导出数据长度: {len(export_data)} 字符")