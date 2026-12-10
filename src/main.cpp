#include "winscope/collector.hpp"
#include "winscope/queue.hpp"
#include "winscope/storage.hpp"
#include <atomic>
#include <csignal>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <random>
#include <thread>
namespace {
volatile std::sig_atomic_t interrupted=0;
void signal_handler(int){interrupted=1;}
std::string new_id(){std::random_device rd;return std::to_string(winscope::utc_ms())+"-"+std::to_string(rd());}
int number(const std::string& s,int min,int max){std::size_t used{};const int n=std::stoi(s,&used);if(used!=s.size() || n<min || n>max)throw std::invalid_argument("numeric option out of range");return n;}
}
int main(int argc,char** argv){
    try{
        std::string db="data/winscope.db",id=new_id(),stop_file;
        int duration=60,interval=1000,capacity=32,storage_delay=0;
        bool simulate=false,processes=true;
        for(int i=1;i<argc;++i){
            const std::string arg=argv[i];
            auto value=[&](){if(i+1>=argc)throw std::invalid_argument("missing value for "+arg);return std::string(argv[++i]);};
            if(arg=="--db")db=value();else if(arg=="--session")id=value();else if(arg=="--stop-file")stop_file=value();
            else if(arg=="--duration")duration=number(value(),1,86400);
            else if(arg=="--interval")interval=number(value(),1000,5000);
            else if(arg=="--queue-capacity")capacity=number(value(),1,4096);
            else if(arg=="--storage-delay-ms")storage_delay=number(value(),0,10000);
            else if(arg=="--simulate")simulate=true;else if(arg=="--no-processes")processes=false;
            else if(arg=="--help"){
                std::cout<<"winscope [--db PATH] [--duration SECONDS(1..86400)] [--interval 1000|2000|5000]\n"
                    "         [--simulate] [--no-processes] [--session ID] [--stop-file PATH]\n"
                    "         [--queue-capacity N] [--storage-delay-ms N (test fault injection)]\n";return 0;
            }else throw std::invalid_argument("unknown option: "+arg);
        }
        if(interval!=1000 && interval!=2000 && interval!=5000)throw std::invalid_argument("interval must be 1000, 2000 or 5000");
        std::unique_ptr<winscope::Collector> collector;
        if(simulate)collector=winscope::make_synthetic_collector(processes);
#ifdef _WIN32
        else collector=winscope::make_windows_collector(processes);
#else
        else throw std::runtime_error("Real collection requires Windows. Use --simulate for labelled synthetic data.");
#endif
        const auto parent=std::filesystem::path(db).parent_path();
        if(!parent.empty())std::filesystem::create_directories(parent);
        winscope::Storage storage(db);storage.begin_session(id,simulate,interval,processes);
        winscope::BoundedQueue<winscope::Sample> queue(static_cast<std::size_t>(capacity));
        std::atomic<bool> writer_failed{false};std::exception_ptr writer_error;
        std::thread writer([&]{
            try{
                while(auto s=queue.pop()){
                    std::vector<winscope::Sample> batch;batch.push_back(std::move(*s));
                    while(batch.size()<8){auto next=queue.try_pop();if(!next)break;batch.push_back(std::move(*next));}
                    if(storage_delay)std::this_thread::sleep_for(std::chrono::milliseconds(storage_delay));
                    storage.write_batch(id,batch);
                }
            }catch(...){writer_error=std::current_exception();writer_failed=true;queue.close();}
        });
        std::signal(SIGINT,signal_handler);std::signal(SIGTERM,signal_handler);
        std::cout<<"SESSION "<<id<<(simulate ? " [SIMULATED]":" [WINDOWS]")<<std::endl;
        std::int64_t expected=0,dropped=0,missed=0;
        const auto start=winscope::Clock::now(),end=start+std::chrono::seconds(duration);
        auto next=start;
        std::exception_ptr sampler_error;
        try{
            while(!interrupted && !writer_failed && winscope::Clock::now()<end){
                if(!stop_file.empty() && std::filesystem::exists(stop_file))break;
                const auto now=winscope::Clock::now();
                if(now<next){std::this_thread::sleep_for(std::chrono::milliseconds(20));continue;}
                const auto elapsed=std::chrono::duration_cast<std::chrono::milliseconds>(now-start).count();
                auto s=collector->collect(expected,elapsed);
                s.collection_ms=std::chrono::duration<double,std::milli>(winscope::Clock::now()-now).count();
                ++expected;
                if(!queue.try_push(std::move(s)))++dropped;
                next+=std::chrono::milliseconds(interval);
                const auto after=winscope::Clock::now();
                while(next<after && next<end){++missed;++expected;next+=std::chrono::milliseconds(interval);}
            }
        }catch(...){sampler_error=std::current_exception();}
        queue.close();writer.join();
        const bool failed=writer_failed || static_cast<bool>(sampler_error);
        storage.finish(id,expected,dropped,missed,queue.high_water(),failed ? "failed":"completed");
        if(writer_error)std::rethrow_exception(writer_error);
        if(sampler_error)std::rethrow_exception(sampler_error);
        std::cout<<"Completed. Expected="<<expected<<" dropped="<<dropped<<" missed="<<missed<<std::endl;
        return 0;
    }catch(const std::exception& e){std::cerr<<"winscope: "<<e.what()<<'\n';return 1;}
}
