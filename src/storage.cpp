#include "winscope/storage.hpp"
#include <stdexcept>
#include <type_traits>
namespace winscope {
namespace {
void check(sqlite3* db,int code) {
    if (code!=SQLITE_OK && code!=SQLITE_DONE) throw std::runtime_error(sqlite3_errmsg(db));
}
void exec(sqlite3* db,const char* sql) {check(db,sqlite3_exec(db,sql,nullptr,nullptr,nullptr));}
class Statement {
    sqlite3* db_;
public:
    sqlite3_stmt* stmt{};
    Statement(sqlite3* db,const char* sql):db_(db) {check(db,sqlite3_prepare_v2(db,sql,-1,&stmt,nullptr));}
    ~Statement(){sqlite3_finalize(stmt);}
    void text(int n,const std::string& s){check(db_,sqlite3_bind_text(stmt,n,s.c_str(),-1,SQLITE_TRANSIENT));}
    void integer(int n,std::int64_t v){check(db_,sqlite3_bind_int64(stmt,n,v));}
    void real(int n,double v){check(db_,sqlite3_bind_double(stmt,n,v));}
    template<class T> void opt(int n,std::optional<T> v){
        if (!v) check(db_,sqlite3_bind_null(stmt,n));
        else if constexpr (std::is_floating_point_v<T>) real(n,*v);
        else integer(n,static_cast<std::int64_t>(*v));
    }
    void run(){check(db_,sqlite3_step(stmt)); check(db_,sqlite3_reset(stmt)); check(db_,sqlite3_clear_bindings(stmt));}
};
}
Storage::Storage(const std::string& path) {
    if (sqlite3_open(path.c_str(),&db_)!=SQLITE_OK) {
        const std::string error=db_ ? sqlite3_errmsg(db_):"SQLite allocation failed";
        sqlite3_close(db_); db_=nullptr; throw std::runtime_error(error);
    }
    try {
        sqlite3_busy_timeout(db_,5000);
        exec(db_,"PRAGMA journal_mode=WAL; PRAGMA synchronous=NORMAL; PRAGMA foreign_keys=ON;");
        Statement version(db_,"PRAGMA user_version");
        if (sqlite3_step(version.stmt)!=SQLITE_ROW || sqlite3_column_int(version.stmt,0)>1)
            throw std::runtime_error("Unsupported database schema version");
        exec(db_,R"sql(
CREATE TABLE IF NOT EXISTS sessions(
 id TEXT PRIMARY KEY, started_utc_ms INTEGER NOT NULL, ended_utc_ms INTEGER,
 interval_ms INTEGER NOT NULL, simulated INTEGER NOT NULL, processes_enabled INTEGER NOT NULL,
 app_version TEXT NOT NULL, expected_samples INTEGER DEFAULT 0, dropped_samples INTEGER DEFAULT 0,
 missed_intervals INTEGER DEFAULT 0, queue_high_water INTEGER DEFAULT 0, status TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS samples(
 session_id TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE, sequence INTEGER NOT NULL,
 utc_ms INTEGER NOT NULL, elapsed_ms INTEGER NOT NULL, collection_ms REAL NOT NULL,
 cpu_percent REAL, memory_total_bytes INTEGER, memory_available_bytes INTEGER,
 disk_read_bps REAL, disk_write_bps REAL, disk_latency_ms REAL,
 status TEXT NOT NULL, error TEXT NOT NULL, PRIMARY KEY(session_id,sequence));
CREATE TABLE IF NOT EXISTS process_samples(
 session_id TEXT NOT NULL, sequence INTEGER NOT NULL, pid INTEGER NOT NULL,
 created_ticks INTEGER, name TEXT NOT NULL, cpu_percent REAL, working_set_bytes INTEGER,
 private_bytes INTEGER, read_bytes_delta INTEGER, write_bytes_delta INTEGER,
 status TEXT NOT NULL, error TEXT NOT NULL,
 FOREIGN KEY(session_id,sequence) REFERENCES samples(session_id,sequence) ON DELETE CASCADE);
CREATE INDEX IF NOT EXISTS process_identity ON process_samples(session_id,pid,created_ticks,sequence);
CREATE INDEX IF NOT EXISTS process_timeline ON process_samples(session_id,sequence);
PRAGMA user_version=1;
)sql");
    } catch (...) {sqlite3_close(db_); db_=nullptr; throw;}
}
Storage::~Storage(){sqlite3_close(db_);}
void Storage::begin_session(const std::string& id,bool simulated,int interval,bool processes){
    Statement s(db_,"INSERT INTO sessions(id,started_utc_ms,interval_ms,simulated,processes_enabled,app_version,status) VALUES(?,?,?,?,?,'0.1.0','recording')");
    s.text(1,id); s.integer(2,utc_ms()); s.integer(3,interval); s.integer(4,simulated); s.integer(5,processes); s.run();
}
void Storage::write_batch(const std::string& id,const std::vector<Sample>& samples){
    exec(db_,"BEGIN IMMEDIATE");
    try {
        Statement s(db_,"INSERT INTO samples VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)");
        Statement p(db_,"INSERT INTO process_samples VALUES(?,?,?,?,?,?,?,?,?,?,?,?)");
        for(const auto& v:samples){
            s.text(1,id); s.integer(2,v.sequence); s.integer(3,v.utc_ms); s.integer(4,v.elapsed_ms);
            s.real(5,v.collection_ms); s.opt(6,v.cpu); s.opt(7,v.memory_total); s.opt(8,v.memory_available);
            s.opt(9,v.disk_read_bps); s.opt(10,v.disk_write_bps); s.opt(11,v.disk_latency_ms);
            s.text(12,v.status); s.text(13,v.error); s.run();
            for(const auto& v2:v.processes){
                p.text(1,id); p.integer(2,v.sequence); p.integer(3,v2.pid); p.opt(4,v2.created);
                p.text(5,v2.name); p.opt(6,v2.cpu); p.opt(7,v2.working_set); p.opt(8,v2.private_bytes);
                p.opt(9,v2.read_delta); p.opt(10,v2.write_delta); p.text(11,v2.status); p.text(12,v2.error); p.run();
            }
        }
        exec(db_,"COMMIT");
    } catch (...) {sqlite3_exec(db_,"ROLLBACK",nullptr,nullptr,nullptr); throw;}
}
void Storage::finish(const std::string& id,std::int64_t expected,std::int64_t dropped,
                     std::int64_t missed,std::size_t high,const std::string& status){
    Statement s(db_,"UPDATE sessions SET ended_utc_ms=?,expected_samples=?,dropped_samples=?,missed_intervals=?,queue_high_water=?,status=? WHERE id=?");
    s.integer(1,utc_ms()); s.integer(2,expected); s.integer(3,dropped); s.integer(4,missed);
    s.integer(5,static_cast<std::int64_t>(high)); s.text(6,status); s.text(7,id); s.run();
}
}
