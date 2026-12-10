#include "winscope/math.hpp"
#include "winscope/queue.hpp"
#include "winscope/storage.hpp"
#include "winscope/collector.hpp"
#include <filesystem>
#include <future>
#include <iostream>
#include <stdexcept>
#include <thread>
#define REQUIRE(x) do {if(!(x))throw std::runtime_error("FAILED: " #x);} while(false)
int main(){
    using namespace winscope;
    try{
        REQUIRE(!cpu_percent({1,2,3},{1,2,3}));
        REQUIRE(!cpu_percent({2,3,4},{1,4,5}));
        REQUIRE(!cpu_percent({0,0,0},{100,20,20}));
        REQUIRE(std::abs(*cpu_percent({100,200,100},{140,300,200})-80.0)<0.001);
        REQUIRE(std::abs(*process_cpu(0,10000000,1.0,4)-25.0)<0.001);
        REQUIRE(!process_cpu(10,9,1.0,4));REQUIRE(!process_cpu(0,1,0,4));REQUIRE(!process_cpu(0,1,1,0));
        BoundedQueue<int> q(1);REQUIRE(q.try_push(1));REQUIRE(!q.try_push(2));REQUIRE(q.pop()==1);
        REQUIRE(q.push(3));q.close();REQUIRE(!q.push(4));REQUIRE(q.pop()==3);REQUIRE(!q.pop());REQUIRE(q.high_water()==1);
        BoundedQueue<int> blocked(1);REQUIRE(blocked.push(1));
        auto future=std::async(std::launch::async,[&]{return blocked.push(2);});
        blocked.close();REQUIRE(!future.get());REQUIRE(blocked.pop()==1);
        BoundedQueue<int> concurrent(8);
        auto producer=std::async(std::launch::async,[&]{for(int i=0;i<10000;++i)REQUIRE(concurrent.push(i));concurrent.close();});
        int count=0;while(auto n=concurrent.pop()){REQUIRE(*n==count);++count;}producer.get();REQUIRE(count==10000);
        auto synthetic=make_synthetic_collector(true);auto first=synthetic->collect(0,0);
        REQUIRE(!first.cpu);REQUIRE(first.processes.size()==1);REQUIRE(synthetic->collect(1,1000).cpu.has_value());
        const auto path=std::filesystem::temp_directory_path()/("winscope-test-"+std::to_string(utc_ms())+".db");
        {
            Storage store(path.string());store.begin_session("test",true,1000,true);
            store.write_batch("test",{first});
            bool duplicate_failed=false;try{store.write_batch("test",{synthetic->collect(1,1000),first});}catch(...){duplicate_failed=true;}
            REQUIRE(duplicate_failed); // Transaction rolls back even the first row in the failed batch.
            store.finish("test",1,0,0,1,"completed");
        }
        sqlite3* db=nullptr;REQUIRE(sqlite3_open(path.string().c_str(),&db)==SQLITE_OK);
        sqlite3_stmt* stmt=nullptr;REQUIRE(sqlite3_prepare_v2(db,"SELECT COUNT(*),cpu_percent FROM samples",-1,&stmt,nullptr)==SQLITE_OK);
        REQUIRE(sqlite3_step(stmt)==SQLITE_ROW);REQUIRE(sqlite3_column_int(stmt,0)==1);REQUIRE(sqlite3_column_type(stmt,1)==SQLITE_NULL);
        sqlite3_finalize(stmt);sqlite3_close(db);std::filesystem::remove(path);
        std::cout<<"All core tests passed\n";return 0;
    }catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
}
