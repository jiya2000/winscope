#include "winscope/model.hpp"
#include "winscope/queue.hpp"
#include <algorithm>
#include <array>
#include <cstdio>
#include <cmath>
#include <filesystem>
#include <iomanip>
#include <iostream>
#include <memory>
#include <numeric>
#include <thread>
#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>
#else
#include <sys/resource.h>
#endif
namespace {
using winscope::Clock;
double cpu_seconds(){
#ifdef _WIN32
    FILETIME c{},e{},k{},u{};
    if(!GetProcessTimes(GetCurrentProcess(),&c,&e,&k,&u))throw std::runtime_error("GetProcessTimes failed");
    auto ticks=[](FILETIME t){return (static_cast<std::uint64_t>(t.dwHighDateTime)<<32)|t.dwLowDateTime;};
    return static_cast<double>(ticks(k)+ticks(u))/1e7;
#else
    rusage r{};if(getrusage(RUSAGE_SELF,&r))throw std::runtime_error("getrusage failed");
    return static_cast<double>(r.ru_utime.tv_sec+r.ru_stime.tv_sec)+
        static_cast<double>(r.ru_utime.tv_usec+r.ru_stime.tv_usec)/1e6;
#endif
}
struct Record {std::array<char,256> bytes{}; Clock::time_point created;};
Record make_record(std::size_t index){
    Record r;r.created=Clock::now();
    // Fixed deterministic records let the runner verify byte-for-byte equivalence.
    r.bytes.fill('x');const auto text=std::to_string(index);
    std::copy(text.begin(),text.end(),r.bytes.begin());r.bytes.back()='\n';return r;
}
void write(FILE* file,const char* data,std::size_t count){
    if(std::fwrite(data,1,count,file)!=count || std::fflush(file)!=0)throw std::runtime_error("output write/flush failed");
}
double percentile(std::vector<double> values,double q){
    std::sort(values.begin(),values.end());
    return values[static_cast<std::size_t>(std::ceil(q*static_cast<double>(values.size())))-1];
}
int positive(const std::string& s,int maximum){std::size_t used{};int n=std::stoi(s,&used);if(used!=s.size() || n<1 || n>maximum)throw std::invalid_argument("numeric argument out of range");return n;}
}
int main(int argc,char** argv){
    try{
        std::string mode="sync",output="telemetry.bin";int records=50000,batch_size=64,capacity=4096;
        for(int i=1;i<argc;++i){
            std::string arg=argv[i];
            auto value=[&](){if(i+1>=argc)throw std::invalid_argument("missing argument");return std::string(argv[++i]);};
            if(arg=="--mode")mode=value();else if(arg=="--output")output=value();
            else if(arg=="--records")records=positive(value(),10000000);
            else if(arg=="--batch-size")batch_size=positive(value(),4096);
            else if(arg=="--capacity")capacity=positive(value(),65536);
            else throw std::invalid_argument("unknown argument "+arg);
        }
        if(mode!="sync" && mode!="batched")throw std::invalid_argument("mode must be sync or batched");
        if(std::filesystem::exists(output))throw std::runtime_error("Refusing to overwrite existing benchmark output");
        std::unique_ptr<FILE,decltype(&std::fclose)> file(std::fopen(output.c_str(),"wb"),&std::fclose);
        if(!file)throw std::runtime_error("Cannot open benchmark output");
        std::vector<double> latencies;latencies.reserve(static_cast<std::size_t>(records));
        std::size_t writes=0,high_water=0;
        const auto cpu_start=cpu_seconds();const auto start=Clock::now();
        if(mode=="sync"){
            for(int i=0;i<records;++i){auto r=make_record(static_cast<std::size_t>(i));write(file.get(),r.bytes.data(),r.bytes.size());++writes;
                latencies.push_back(std::chrono::duration<double,std::micro>(Clock::now()-r.created).count());}
        }else{
            winscope::BoundedQueue<Record> queue(static_cast<std::size_t>(capacity));
            std::exception_ptr error;
            std::thread consumer([&]{
                try{
                    while(auto first=queue.pop()){
                        std::vector<Record> batch;batch.reserve(static_cast<std::size_t>(batch_size));batch.push_back(std::move(*first));
                        while(batch.size()<static_cast<std::size_t>(batch_size)){
                            auto next=queue.try_pop();if(!next)break;batch.push_back(std::move(*next));
                        }
                        std::vector<char> bytes;bytes.reserve(batch.size()*256);
                        for(const auto& r:batch)bytes.insert(bytes.end(),r.bytes.begin(),r.bytes.end());
                        write(file.get(),bytes.data(),bytes.size());++writes;
                        const auto done=Clock::now();
                        for(const auto& r:batch)latencies.push_back(std::chrono::duration<double,std::micro>(done-r.created).count());
                    }
                }catch(...){error=std::current_exception();queue.close();}
            });
            try{
                for(int i=0;i<records;++i)if(!queue.push(make_record(static_cast<std::size_t>(i))))break;
            }catch(...){queue.close();consumer.join();throw;}
            queue.close();consumer.join();if(error)std::rethrow_exception(error);high_water=queue.high_water();
        }
        const double wall=std::chrono::duration<double>(Clock::now()-start).count(),cpu=cpu_seconds()-cpu_start;
        if(latencies.size()!=static_cast<std::size_t>(records))throw std::runtime_error("Incomplete output");
        const double mean=std::accumulate(latencies.begin(),latencies.end(),0.0)/static_cast<double>(latencies.size());
        std::cout<<std::fixed<<std::setprecision(6)<<"{\"mode\":\""<<mode<<"\",\"records\":"<<records
            <<",\"bytes\":"<<static_cast<std::uint64_t>(records)*256<<",\"wall_seconds\":"<<wall
            <<",\"cpu_seconds\":"<<cpu<<",\"records_per_second\":"<<records/wall
            <<",\"latency_mean_us\":"<<mean<<",\"latency_p50_us\":"<<percentile(latencies,0.5)
            <<",\"latency_p95_us\":"<<percentile(latencies,0.95)<<",\"latency_p99_us\":"<<percentile(latencies,0.99)
            <<",\"write_flush_calls\":"<<writes<<",\"queue_high_water\":"<<high_water<<"}\n";
        return 0;
    }catch(const std::exception& e){std::cerr<<"telemetry_bench: "<<e.what()<<'\n';return 1;}
}
